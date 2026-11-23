"""The argument handling both entry points share."""
import sys

from robolease import __version__

EXIT_OK = 0
EXIT_USAGE = 2


def run(prog, summary, argv):
    """Answer `--version` or `--help`; anything else is a usage error. Returns the exit code."""
    args = sys.argv[1:] if argv is None else list(argv)
    usage = "usage: %s [--version | --help]" % prog
    if args == ["--version"]:
        print("%s %s" % (prog, __version__))
        return EXIT_OK
    if args == ["--help"]:
        print(usage)
        print()
        print(summary)
        print()
        print("options:")
        print("  --version  print the version and exit")
        print("  --help     print this help and exit")
        return EXIT_OK
    print(usage, file=sys.stderr)
    return EXIT_USAGE
