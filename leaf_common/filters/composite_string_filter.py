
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

from leaf_common.filters.string_filter import StringFilter


class CompositeStringFilter(StringFilter):
    """
    An implementation of the StringFilter interface which puts together
    multiple string filter operations in a certain order
    """

    def __init__(self, filters: Optional[List[StringFilter]] = None) -> None:
        """
        Constructor

        :param filters: A list of StringFilter class instances to apply in order
        """

        self._filters: List[StringFilter] = []

        if filters is not None:
            one_filter: Optional[StringFilter] = None
            for one_filter in filters:
                typed_filter: StringFilter = one_filter
                self.add_filter(typed_filter)

    def add_filter(self, new_filter: StringFilter) -> None:
        """
        :param new_filter: The StringFilter to be added to the list to be applied
        """
        self._filters.append(new_filter)

    def filter(self, in_string: str) -> str:
        """
        :param in_string: an input string to filter
        :return: a filtered version of the in_string, according to implementation policy
        """
        accumulator: str = in_string

        string_filter: Optional[StringFilter] = None
        for string_filter in self._filters:
            accumulator = string_filter.filter(accumulator)

        return accumulator
