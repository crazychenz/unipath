package grammar

import "testing"

type rules struct{}

func (rules) SingleOutput(typ, driver string) bool { return true }
func (rules) Default(typ, driver, key string) (string, bool) {
	if key == "id.occurrence" {
		return "last", true
	}
	return "", false
}

func TestREADMEExamples(t *testing.T) {
	nvme := Element{Type: "dev", Driver: "nvme"}
	nvme.AddFilter("hint.serial", "S64DNX0T123456", "")
	nvme.AddFilter("hint.model", "Samsung SSD 980", "")
	gpt := Element{Type: "dev", Driver: "gpt"}
	gpt.AddFilter("id.index", "2", "")
	gpt.AddFilter("id.guid", "5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b", "")
	ext4 := Element{Type: "ns", Driver: "ext4", Name: "home/me/a.zip"}
	ext4.AddFilter("is.mtime", "1764323998", "")
	ext4.AddFilter("is.inode", "1310725", "")
	dat := Element{Type: "dat"}
	dat.AddFilter("is.size", "9120", "")
	dat.AddFilter("is.hash", "md5:::aa,sha256:::bb", "")
	c := Chain{nvme, gpt, ext4, dat}

	wantCanon := "dev+nvme:/?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456" +
		"#dev+gpt:/?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2" +
		"#ns+ext4:/home/me/a.zip?is.inode=1310725&is.mtime=1764323998" +
		"#dat:/?is.hash=md5:::aa,sha256:::bb&is.size=9120"
	if got := c.Render(Canonical, rules{}); got != wantCanon {
		t.Errorf("canonical:\n got %s\nwant %s", got, wantCanon)
	}
	wantBrief := "nvme:?hint.model=Samsung%20SSD%20980&hint.serial=S64DNX0T123456" +
		"#gpt:?id.guid=5e2a9a6c-1f08-4b7d-8c41-0d52aa77f19b&id.index=2" +
		"#ext4:/home/me/a.zip?is.inode=1310725&is.mtime=1764323998" +
		"#dat:?is.hash=md5:aa,sha256:bb&is.size=9120"
	if got := c.Render(Brief, rules{}); got != wantBrief {
		t.Errorf("brief:\n got %s\nwant %s", got, wantBrief)
	}
}

func TestNameRules(t *testing.T) {
	cases := []struct {
		name, want string
	}{
		{"etc/passwd", "ns+tar:/etc/passwd"},
		{"/etc/passwd", "ns+tar://etc/passwd"},
		{"./etc/passwd", "ns+tar:/./etc/passwd"},
		{"", "ns+tar:/"},
		{"a#b?c'd", "ns+tar:/a%23b%3Fc%27d"},
	}
	for _, c := range cases {
		e := Element{Type: "ns", Driver: "tar", Name: c.name}
		if got := e.Render(Canonical, nil); got != c.want {
			t.Errorf("%q: got %s want %s", c.name, got, c.want)
		}
	}
}

func TestNativeElement(t *testing.T) {
	e := Element{Type: "ns", Driver: "https", Native: true, Authority: "host.example.com", Name: "dl",
		NativeKeys: []KV{{Key: "file", Value: "a.zip", HasValue: true}, {Key: "rev", Value: "7", HasValue: true},
			{Key: "id.token", Value: "abc", HasValue: true}, {Key: "~x", Value: "1", HasValue: true}, {Key: "bare"}}}
	e.AddFilter("is.size", "48211", "")
	want := "https://host.example.com/dl?file=a.zip&rev=7&~id.token=abc&~~x=1&bare&is.size=48211"
	if got := e.Render(Canonical, nil); got != want {
		t.Errorf("got %s\nwant %s", got, want)
	}
	s3 := Element{Type: "ns", Driver: "s3", Native: true, Authority: "bucket-x", Name: "odd?name.txt"}
	if got := s3.Render(Canonical, nil); got != "s3://bucket-x/odd%3Fname.txt" {
		t.Errorf("got %s", got)
	}
}

func TestBriefDropsDefaults(t *testing.T) {
	e := Element{Type: "ns", Driver: "zip", Name: "b.txt"}
	e.AddFilter("id.occurrence", "last", "")
	if got := e.Render(Canonical, rules{}); got != "ns+zip:/b.txt?id.occurrence=last" {
		t.Errorf("canonical %s", got)
	}
	if got := e.Render(Brief, rules{}); got != "zip:/b.txt" {
		t.Errorf("brief %s", got)
	}
}
