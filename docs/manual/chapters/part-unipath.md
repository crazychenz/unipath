<h1 class="part-opener">Unipath</h1>

Somebody sends you a file name. It's a perfectly good file name, and it's useless, because it's the name of a file on *their* computer.

Every program that looks at files has this problem sooner or later. It finds something on a disk, in an image, in an archive, and then it has to tell somebody where that was. Usually it prints a path, and a path only
covers the middle of the way. It leaves out the disk at one end, and whatever is inside the file at the other.

This part is about a way to write down all of it, in one line, so that a person can read it and a program can follow it. It's called a **unipath**, for *universal path*. You'll learn to read one, to get
one for any file, to carry it on into the file with pparse, and to use it for things that a file name can't do.
