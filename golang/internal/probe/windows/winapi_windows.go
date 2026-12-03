//go:build windows

package windows

import (
	"encoding/binary"
	"fmt"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"golang.org/x/sys/windows"

	"unipath/internal/probe"
)

// IOCTL codes (winioctl.h).
const (
	ioctlVolumeGetVolumeDiskExtents = 0x00560000
	ioctlStorageQueryProperty       = 0x002D1400
	ioctlDiskGetDriveLayoutEx       = 0x00070050
)

// volumeNameDOS asks GetFinalPathNameByHandle for the DOS (drive letter) form.
const volumeNameDOS = 0x0

// All the structures below are decoded from byte buffers with explicit
// little-endian reads (Windows is little-endian on every architecture), not
// by overlaying Go structs, so layout and alignment never depend on GOARCH.
var le = binary.LittleEndian

// Prober translates paths on Windows.
type Prober struct{ opts probe.Options }

// New builds a prober for the running system.
func New(o probe.Options) *Prober { return &Prober{opts: o} }

func utf16Ptr(s string) *uint16 {
	p, err := windows.UTF16PtrFromString(s)
	if err != nil {
		return nil
	}
	return p
}

// openQuery opens path with no data access, enough for attribute and IOCTL queries.
func openQuery(path string, flags uint32) (windows.Handle, error) {
	p, err := windows.UTF16PtrFromString(path)
	if err != nil {
		return windows.InvalidHandle, err
	}
	return windows.CreateFile(p, 0, windows.FILE_SHARE_READ|windows.FILE_SHARE_WRITE|windows.FILE_SHARE_DELETE,
		nil, windows.OPEN_EXISTING, flags, 0)
}

func ioctl(h windows.Handle, code uint32, in []byte, outSize int) ([]byte, error) {
	out := make([]byte, outSize)
	var n uint32
	var inp *byte
	if len(in) > 0 {
		inp = &in[0]
	}
	if err := windows.DeviceIoControl(h, code, inp, uint32(len(in)), &out[0], uint32(len(out)), &n, nil); err != nil {
		return nil, err
	}
	return out[:n], nil
}

func cstring(buf []byte, off uint32) string {
	if off == 0 || int(off) >= len(buf) {
		return ""
	}
	end := int(off)
	for end < len(buf) && buf[end] != 0 {
		end++
	}
	return string(buf[off:end])
}

// Probe implements probe.Prober.
func (p *Prober) Probe(target string) (*probe.Result, error) {
	res := &probe.Result{Input: target}
	abs, err := filepath.Abs(target)
	if err != nil {
		return nil, err
	}
	flags := uint32(windows.FILE_FLAG_BACKUP_SEMANTICS)
	if p.opts.NoFollow {
		flags |= windows.FILE_FLAG_OPEN_REPARSE_POINT
	}
	h, err := openQuery(abs, flags)
	if err != nil {
		return nil, err
	}
	defer windows.CloseHandle(h)

	var info windows.ByHandleFileInformation
	if err := windows.GetFileInformationByHandle(h, &info); err != nil {
		return nil, fmt.Errorf("GetFileInformationByHandle: %w", err)
	}
	isDir := info.FileAttributes&windows.FILE_ATTRIBUTE_DIRECTORY != 0
	isReparse := info.FileAttributes&windows.FILE_ATTRIBUTE_REPARSE_POINT != 0
	facts := probe.Facts{
		Dir:      isDir,
		Regular:  !isDir && !(p.opts.NoFollow && isReparse),
		Size:     int64(info.FileSizeHigh)<<32 | int64(info.FileSizeLow),
		MTime:    time.Unix(0, info.LastWriteTime.Nanoseconds()),
		Inode:    uint64(info.FileIndexHigh)<<32 | uint64(info.FileIndexLow),
		HasInode: true,
	}
	res.Kind = probe.Kind(facts)

	buf := make([]uint16, 32768)
	n, err := windows.GetFinalPathNameByHandle(h, &buf[0], uint32(len(buf)), volumeNameDOS)
	if err != nil || int(n) >= len(buf) {
		return nil, fmt.Errorf("GetFinalPathNameByHandle: %v", err)
	}
	final := windows.UTF16ToString(buf[:n])
	res.RealPath = strings.TrimPrefix(final, `\\?\`)

	v := VolumeInfo{FinalPath: final}
	mp := make([]uint16, 1024)
	if err := windows.GetVolumePathName(utf16Ptr(final), &mp[0], uint32(len(mp))); err != nil {
		return nil, fmt.Errorf("GetVolumePathName: %w", err)
	}
	v.MountPoint = windows.UTF16ToString(mp)
	v.DriveType = windows.GetDriveType(utf16Ptr(v.MountPoint))

	label := make([]uint16, 261)
	fsn := make([]uint16, 261)
	if err := windows.GetVolumeInformation(utf16Ptr(v.MountPoint), &label[0], uint32(len(label)), nil, nil, nil, &fsn[0], uint32(len(fsn))); err != nil {
		res.Warn("GetVolumeInformation: %v", err)
	} else {
		v.Label, v.FSName = windows.UTF16ToString(label), windows.UTF16ToString(fsn)
	}

	if _, _, _, unc := ParseUNC(final); !unc && v.DriveType != driveCDROM {
		v.Disk, v.DiskErr = queryDisk(v.MountPoint)
	}
	Build(res, v)
	probe.Finish(res, abs, facts, p.opts)
	return res, nil
}

// queryDisk finds the disk under a volume and reads its identity and layout.
func queryDisk(mountPoint string) (*DiskInfo, string) {
	guid := make([]uint16, 64)
	if err := windows.GetVolumeNameForVolumeMountPoint(utf16Ptr(mountPoint), &guid[0], uint32(len(guid))); err != nil {
		return nil, "GetVolumeNameForVolumeMountPoint: " + err.Error()
	}
	vol := strings.TrimRight(windows.UTF16ToString(guid), `\`)
	vh, err := openQuery(vol, 0)
	if err != nil {
		return nil, "opening the volume: " + err.Error()
	}
	defer windows.CloseHandle(vh)

	// VOLUME_DISK_EXTENTS: DWORD count, 4 bytes padding, then 24 byte extents
	// {DWORD disk, 4 pad, int64 start, int64 length}.
	ext, err := ioctl(vh, ioctlVolumeGetVolumeDiskExtents, nil, 4096)
	if err != nil || len(ext) < 32 {
		return nil, fmt.Sprintf("disk extents: %v", err)
	}
	d := &DiskInfo{Extents: int(le.Uint32(ext[0:4]))}
	diskNo := le.Uint32(ext[8:12])
	volStart := int64(le.Uint64(ext[16:24]))

	dh, err := openQuery(fmt.Sprintf(`\\.\PhysicalDrive%d`, diskNo), 0)
	if err != nil {
		return nil, "opening the physical drive: " + err.Error()
	}
	defer windows.CloseHandle(dh)

	// STORAGE_PROPERTY_QUERY{PropertyId 0 = StorageDeviceProperty, QueryType 0, 1 byte + padding}
	if desc, err := ioctl(dh, ioctlStorageQueryProperty, make([]byte, 12), 4096); err == nil && len(desc) >= 32 {
		d.Vendor = cstring(desc, le.Uint32(desc[12:16]))
		d.Product = cstring(desc, le.Uint32(desc[16:20]))
		d.Serial = cstring(desc, le.Uint32(desc[24:28]))
		d.BusType = le.Uint32(desc[28:32])
	}

	// DRIVE_LAYOUT_INFORMATION_EX: style, count, 40 byte union, then 144 byte entries.
	for size := 1 << 16; size <= 1<<22; size *= 4 {
		lay, err := ioctl(dh, ioctlDiskGetDriveLayoutEx, nil, size)
		if err != nil {
			if errno, ok := err.(syscall.Errno); ok && (errno == windows.ERROR_INSUFFICIENT_BUFFER || errno == windows.ERROR_MORE_DATA) {
				continue
			}
			return d, ""
		}
		if len(lay) < 48 {
			return d, ""
		}
		d.PartitionStyle = le.Uint32(lay[0:4])
		count := int(le.Uint32(lay[4:8]))
		if d.PartitionStyle == styleMBR {
			d.MBRSignature = le.Uint32(lay[8:12])
		}
		for i := 0; i < count; i++ {
			o := 48 + 144*i
			if o+144 > len(lay) {
				break
			}
			if int64(le.Uint64(lay[o+8:o+16])) != volStart {
				continue
			}
			d.HasPartition = true
			d.PartitionNumber = le.Uint32(lay[o+24 : o+28])
			if d.PartitionStyle == styleGPT {
				copy(d.GPTID[:], lay[o+48:o+64]) // PartitionId inside the GPT union
			}
			break
		}
		return d, ""
	}
	return d, ""
}
