
# Copyright © 2019-2026 Cognizant Technology Solutions Corp, www.cognizant.com.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# END COPYRIGHT

from typing import List
from typing import Optional

from errno import EPIPE
from logging import ERROR
from logging import INFO
from logging import Logger
from logging import getLogger
from sys import exc_info
import sys

from io import StringIO


class StreamToLogger(StringIO):
    """
    File-like stream object that redirects writes to a logger instance.
    Riffed on from original suggestion at:
    https://stackoverflow.com/questions/11124093/redirect-python-print-output-to-logger/11124247
    """

    def __init__(self, logger: Logger, log_level: int = INFO) -> None:
        """
        Constructor.

        :param logger: The logger to redirect write() calls to.
        :param log_level: The integer logging level at which the writes() will be
                    written.  Default is logging.INFO.
        """
        super().__init__()

        self.logger: Logger = logger
        self.log_level: int = log_level

        # These two compose the stacks that help us avoid infinite recursion
        # in cases where loggers are set up to go to stdout
        self.last_logged: List[str] = []
        self.last_num_lines_logged: List[int] = []

    def write(self, in_string: str) -> int:
        """
        Write the string s to the stream and return the number of characters
        written.  The "stream" in this case is really any set of logging
        handlers set up by LoggingSetup.  Any one of these can be stdout,
        which this method is meant to subvert.

        :param s: the string to write to the log
        :return: the number of characters written
        """

        # Monitor what is coming in.
        stripped: str = in_string.rstrip()
        lines: List[str] = stripped.splitlines()
        num_lines: int = len(lines)

        # Look to break infinite loops in logging exceptions
        # _ is Pythonic for unused variable
        exception_type, exception_value, _ = exc_info()

        # If we have logged something before in this call stack
        dont_log_1: bool = len(self.last_num_lines_logged) > 0
        # ... and we are logging the same number of lines as before
        dont_log_2: bool = dont_log_1 and self.last_num_lines_logged[-1] == num_lines
        # ... and the string we last logged is in the what we are trying to log
        dont_log_3: bool = dont_log_2 and self.last_logged[-1] in stripped

        # Prevent some infinite loops when exceptions happen in loggers when
        # lower-level python logging code encounters a BrokenPipe error.
        dont_log_4: bool = dont_log_3 or \
            (exception_type == BrokenPipeError) or \
            (exception_type == RecursionError) or \
            ((exception_type == OSError) and
             (str(exception_value) == str(EPIPE)))
        dont_log: bool = dont_log_4 or \
            (num_lines > 0 and lines[0].startswith("--- Logging error ---"))

        if dont_log:
            # ... then bail to avoid infinite recursion
            # because the loggers can be set up to send output
            # back out to stdout.
            return 0

        # Push our current information on the stack(s)
        self.last_logged.append(stripped)
        self.last_num_lines_logged.append(num_lines)

        # If multiline, write each line separately with its own log message
        line: Optional[str] = None
        for line in lines:
            line_to_write: str = line.rstrip()
            self.logger.log(self.log_level, line_to_write)

        # Pop our current information off the stack(s)
        self.last_logged.pop()
        self.last_num_lines_logged.pop()

        # Return what write() interface wants, more or less.
        num_chars: int = len(in_string)
        return num_chars

    @classmethod
    def subvert(cls, logger: Optional[Logger] = None, reroute_stdout: bool = True, reroute_stderr: bool = True) -> None:
        """
        Subverts stdout and stderr to separate instances of the python logger
        for this class.
        :param logger: The logger to use for subverting stdout and stderr
                    By default this is None, indicating a new logger
                    will be based off this class.
        :param reroute_stdout: True if stdout should be rerouted to the
                            StreamToLogger.  False otherwise
        :param reroute_stderr: True if stderr should be rerouted to the
                            StreamToLogger.  False otherwise

        """

        # Get the logger
        use_logger: Logger = logger
        if use_logger is None:
            use_logger = getLogger(cls.__name__)

        # Deal with stdout
        info_stream_logger: StreamToLogger = StreamToLogger(use_logger, INFO)
        if reroute_stdout:
            sys.stdout = info_stream_logger

        # Deal with stderr
        error_stream_logger: StreamToLogger = StreamToLogger(use_logger, ERROR)
        if reroute_stderr:
            sys.stderr = error_stream_logger
