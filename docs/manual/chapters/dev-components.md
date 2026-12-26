# One question through unipath

<!-- files from: computer -->

On November 14, 1889, the reporter Nellie Bly left New Jersey on a steamer, to find out whether one could go around the world in less than the eighty days of Jules Verne's novel. She wasn't an explorer. All the steamers and trains she took would have gone without her. Her job was to change from one to the next without missing any. After 72 days, 6 hours and 11 minutes she was back.

`unipath resolve` travels in the same way. The mount table, the device tree and the file system are all there, and each knows one stretch of the way. The program's work is mostly changing trains.

> **The question.** You ask unipath about one file. Which parts of the program have a hand in the answer, and what does each promise to the next?

## The route

Let's follow the most interesting of the three letters, the one in the mounted image. This is the route:

<figure>

![The stops of one request through unipath resolve](../diagrams/unipath-tour.svg)

<figcaption>One request. The dashed part is done once for each device under the file.</figcaption>
</figure>

And this is the same trip in the program itself. A short script prints the important functions as they're called, and the file each one is in:

```console
$ python3 trace.py image/letter.txt
probe                                        linux.py
  real_target                                linux.py
  parse                                      mountinfo.py
  find_mount                                 mountinfo.py
  ns_path                                    mountinfo.py
  mount_elements                             linux.py
    dev_chain                                stack.py
      disk_chain                             stack.py
        loop_chain                           stack.py
          real_target                        linux.py
          parse                              mountinfo.py
          find_mount                         mountinfo.py
          ns_path                            mountinfo.py
          mount_elements                     linux.py
            dev_chain                        stack.py
              disk_chain                     stack.py
                dm_chain                     stack.py
                  dev_chain                  stack.py
                    disk_chain               stack.py
                      dm_chain               stack.py
                        dev_chain            stack.py
                          dev_chain          stack.py
                            disk_chain       stack.py
                          part_element       stack.py
          finish                             common.py
  finish                                     common.py
    hash_file                                common.py
7 steps
```

Look at the shape of it. In the middle, everything from `real_target` to `finish` appears a second time, further to the right. That's the image: a file under a file. We'll get there.

## Stop 1: the command

**Where:** `cli/resolve_cmd.py`. **Promises:** options in, text and an exit status out.

It reads the options, makes a **prober** for this operating system, and hands it one path after the other. At the end it prints. It doesn't know how anything is found out.

One detail matters to scripts. If several paths are given, an error for one of them doesn't stop the others. The exit status is the worst that happened, and an error counts as worse than a partial chain.

## Stop 2: which file is it really?

**Where:** `real_target` in `resolve/linux.py`. **Promises:** an absolute path without links, and the file's date, size and inode number.

Links have to be followed first, because a link can lead to another disk. With `--no-follow`, only the last link stays, since then it's the link itself that you're asking about.

## Stop 3: whose file is it?

**Where:** `resolve/mountinfo.py`. **Promises:** the mounted file system that contains the path, and the path inside it.

Linux has a list of what's mounted where, `/proc/self/mountinfo`. The right entry is the one with the longest matching path. `/home/ana/stick/letter.txt` is in `/`, in `/home` and in `/home/ana/stick`, and it belongs to the last.

*What can go wrong with a comparison of paths?* `/home/anabel` begins with `/home/ana`, and isn't in it. So whole folder names are compared and not characters. If two things are mounted in the same place, the later one covers the earlier, so the later one wins.

## Stop 4: down the devices

**Where:** `resolve/stack.py`. **Promises:** the steps from a root device to the one that the file system is on, or as many as could be found, and whether they're complete.

This is the largest part, and it has a chapter of its own. In short: it looks at a device, asks what's under it, and goes there first. When it comes back, it adds its own step. So the first step in the chain is the last that it reached.

For the letter in the image, the device is a loop device, and what's under it is a file. Now the walker asks the whole program from stop 2 on: where is *this* file? That's the second trip you saw in the output.

If the file system has no device because it's on a server, this stop is skipped. The address of the share takes its place.

## Stop 5: the facts

**Where:** `finish` in `resolve/common.py`. **Promises:** the last two steps, with inode, date, size and checksum.

Up to here nobody has opened the file. Now it's read, from beginning to end, for the checksum. For a large file, this stop takes longer than all others together, a thousand times longer without effort. It's also the place where the world can change under your feet, and that's the subject of another chapter.

## Stop 6: writing it down

**Where:** `render.py`, with the help of `encode.py` and `registry.py`. **Promises:** one spelling for each chain.

Until now there was no text, only objects. Here each step is written, with its keys in order and everything special encoded. The registry says how a driver may be shortened, for the brief form.

That it's the last stop is important. A program that builds the text as it goes will sooner or later have to change something in the middle of it. The provenance would be lost as well: every fact carries a note about where it came from, and that note is in the objects and in `--json`, but not in the unipath.

> **Rule.** Work with objects and write text at the very end. Text is for leaving the program.

## The other direction

Reading a unipath is a much shorter trip. `parse.py` takes the text apart and makes the same objects. `validate.py` looks at the objects, and says which steps don't fit. Neither of them touches a file. You can read a unipath about a disk that no longer exists.

## Where it is in the code

| Stop | Python, in `python/src/thirdparty/unipath/` | Go, in `golang/` |
| --- | --- | --- |
| the command | `cli/resolve_cmd.py` | `cmd/unipath/resolve.go` |
| links | `real_target` in `resolve/linux.py` | `internal/probe/linux/prober.go` |
| mounts | `resolve/mountinfo.py` | `internal/probe/linux/mountinfo.go` |
| devices | `resolve/stack.py`, `resolve/sysfs.py` | `internal/probe/linux/stack.go`, `sysfs.go` |
| facts | `finish`, `hash_file` in `resolve/common.py` | `internal/probe/probe.go` |
| writing | `render.py`, `encode.py` | `internal/grammar`, `internal/encode` |

## Summary

A path becomes a real path, then a mount, then a row of devices, then a row of steps with facts, and at last a line of text. Each part knows one thing. If a mounted image comes up, the whole trip is made again for the file behind it.

## Try it

1. Run `trace.py` for `home/letter.txt` and `team/plan.txt`. Which functions are missing in the second? *(Everything that has to do with devices. The server isn't one.)*
2. You see a wrong path in an `ns+btrfs` step, but the right disk. At which stop would you start looking? *(Stop 3. The path within the file system is worked out there.)*
3. What would have to be added for a Mac? *(A prober: something that turns a path into steps. Stops 1, 5 and 6 could stay as they are.)*
