from leaf_common.utils.hocon_parser.cli import Cli


class Main:
    """Run the optional syntax-checking command as a Python module."""

    @staticmethod
    def main() -> int:
        """
        Execute the syntax checker using process arguments.

        :return: CLI exit status.
        """
        return Cli.main()


if __name__ == "__main__":
    raise SystemExit(Main.main())
