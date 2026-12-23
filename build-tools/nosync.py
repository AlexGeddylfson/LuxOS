"""nosync.py COMMAND...: runs a command whose requests to wait for the disk do
nothing. Installing packages asks for that thousands of times. Only for builds
that start over when interrupted."""
import os, sys
import seccomp

f = seccomp.SyscallFilter(seccomp.ALLOW)
# 32-bit programs too, such as Steam's. A filter kills those it doesn't cover.
f.add_arch(seccomp.Arch.X86)
for call in ('fsync', 'fdatasync', 'sync', 'syncfs', 'sync_file_range', 'msync'):
    f.add_rule(seccomp.ERRNO(0), call)
# Otherwise sudo couldn't be used inside.
f.set_attr(seccomp.Attr.CTL_NNP, 0)
f.load()
os.execvp(sys.argv[1], sys.argv[1:])
