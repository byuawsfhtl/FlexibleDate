from statistics import median
from pydantic import BaseModel, field_validator
from typing import Optional, Literal, ClassVar, NamedTuple
from unidecode import unidecode
from dateutil.parser import parse, ParserError
from datetime import datetime
from collections import Counter
from functools import lru_cache
from edtf import parse_edtf
from enum import Enum
import re
import math

class FlexibleDate(BaseModel):
    """Represents a date.
    """

    class DateModifier(str, Enum):
        """Enum that defines possible modifiers to the date."""
        ABOUT = "about"
        BEFORE = "before"
        AFTER = "after"

    likely_year: Optional[int] = None
    likely_month: Optional[int] = None
    likely_day: Optional[int] = None
    modifier: DateModifier | None = None

    ABOUT_SCORE_MODIFIER: ClassVar = 1.2

    @field_validator('likely_year')
    def validate_likely_year(cls, v:int) -> int: 
        """Validates the likely_year parameter before object initialization.

        Args:
            v (int): the parameter likely_year in FlexibleDate

        Raises:
            ValueError: raises if year is too large or small. BC is represented by negatives.

        Returns:
            int: the validated parameter 
        """        
        if (v is not None) and (v < -100_000 or v > 100_000):
            raise ValueError(f'likely_year must be between -100,000 BC and 100,000 AD')
        return v

    @field_validator('likely_month')
    def validate_likely_month(cls, v:int) -> int:
        """Validates the likely_month parameter before object initialization.

        Args:
            v (int): the parameter likely_month in FlexibleDate

        Raises:
            ValueError: raises if month not in 1 through 12

        Returns:
            int: the validated parameter
        """
        if (v is not None) and (v < 1 or v > 12):
            raise ValueError('likely_month must be between 1 and 12')
        return v

    @field_validator('likely_day')
    def validate_likely_day(cls, v:int) -> int:
        """Validates the likely_day parameter before object initialization.

        Args:
            v (int): the parameter likely_day in FlexibleDate

        Raises:
            ValueError: raises if day not in 1 through 31. This means you can initialize objects 
            with illegal dates, such as Feb 31. Initializing using the createFlexibleDate function 
            will not allow this to happen, and will decipher only valid day-month combos, or None, 
            for each of those attributes

        Returns:
            int: the validated parameter
        """
        if (v is not None) and (v < 1 or v > 31):
            raise ValueError('likely_day must be between 1 and 31')
        return v
    
    def __bool__(self) -> bool:
        """Checks if the date is not null.

        Returns:
            bool: true if the date is not null, false otherwise
        """
        is_null = lambda x: x is None or isinstance(x, float) and math.isnan(x)
        return not (is_null(self.likely_year) and is_null(self.likely_month) and is_null(self.likely_day))
    
    def __str__(self) -> str:
        """Defines the string representation of the object (which is international format).

        Returns:
            str: the string
        """        
        months = {1: 'Jan', 2: 'Feb', 3: 'Mar', 4: 'Apr', 5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Aug', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dec'}
        return ((self.modifier.value if self.modifier else "") +
            (" " if self.modifier and (self.likely_day or self.likely_month or self.likely_year) else "") +
            (str(self.likely_day) if self.likely_day else "") + 
            (" " if self.likely_day and self.likely_month else "") +
            (str(months[self.likely_month]) if self.likely_month else "") +
            (" " if (self.likely_day or self.likely_month) and self.likely_year else "") +
            (str(self.likely_year) if self.likely_year else ""))
        
    def __repr__(self) -> str:
        """Defines the representation of the object (which is international format).

        Returns:
            str: the representation
        """
        if self.likely_year is None: 
            year_conversion = "XXXX"
        else: 
            year_conversion = f'{abs(self.likely_year)}'

            while (len(year_conversion) < 4):
                year_conversion = '0' + year_conversion
            if self.likely_year > 0:
                year_conversion = f'+{year_conversion}'
            elif self.likely_year < 0:
                year_conversion = f'-{year_conversion}'

        before_modifier = ""
        after_modifier = ""
        if self.modifier == self.DateModifier.ABOUT:
            before_modifier = "A"
        elif self.modifier == self.DateModifier.BEFORE:
            before_modifier = "/"
        elif self.modifier == self.DateModifier.AFTER:
            after_modifier = "/"

        if self.likely_day and self.likely_month:
            return f'{before_modifier}{year_conversion}-{"0" if self.likely_month < 10 else ""}{self.likely_month}-{"0" if self.likely_day < 10 else ""}{self.likely_day}{after_modifier}'
        elif self.likely_month:
            return f'{before_modifier}{year_conversion}-{"0" if self.likely_month < 10 else ""}{self.likely_month}{after_modifier}'
        else:
            return f'{before_modifier}{year_conversion}{after_modifier}'

    def __eq__(self, obj:object) -> bool:
        """Overrides the __eq__ method to compare two FlexibleDate objects.

        Args:
            obj (object): the object to compare to

        Returns:
            bool: True if the two objects are equal, False otherwise
        """
        if not isinstance(obj, FlexibleDate):
            return False
        return self.likely_year == obj.likely_year and self.likely_month == obj.likely_month and self.likely_day == obj.likely_day and self.modifier == obj.modifier
    
    def compare_dates(self, date_to_compare: 'FlexibleDate') -> float | int:
        """Compares two flexible dates and gives the comparison a score.

        Args:
            date_to_compare (FlexibleDate): a FlexibleDate object

        Returns:
            float | int: the score
        """    
        score = 100

        both_years = self.likely_year and date_to_compare.likely_year
        both_months = self.likely_month and date_to_compare.likely_month
        both_days = self.likely_day and date_to_compare.likely_day

        if self and date_to_compare:
            shared_non_null_count = 0
            if both_years:
                shared_non_null_count += 1
            if both_months:
                shared_non_null_count += 1
            if both_days:
                shared_non_null_count += 1
            
            weight = 1 / shared_non_null_count if shared_non_null_count > 0 else 1

            scores = []

            if both_days:
                max_diff = 15
                diff = abs(self.likely_day - date_to_compare.likely_day)
                scores.append(max(0, 1 - diff / max_diff) * weight)
            if both_months:
                max_diff = 6
                diff = abs(self.likely_month - date_to_compare.likely_month)
                scores.append(max(0, 1 - diff / max_diff) * weight)
            if both_years:
                max_diff = 20
                diff = abs(self.likely_year - date_to_compare.likely_year)
                if diff >= max_diff:
                    return 0
                scores.append(max(0, 1 - diff / max_diff) * weight)

            score = sum(scores) * 100
            
            if self.modifier == FlexibleDate.DateModifier.ABOUT or date_to_compare.modifier == FlexibleDate.DateModifier.ABOUT:
                modified_score = score * FlexibleDate.ABOUT_SCORE_MODIFIER
                score = 100 if modified_score > 100 else modified_score

        # Return int if whole number, float otherwise
        rounded_score = round(score, 5)
        return int(rounded_score) if rounded_score == int(rounded_score) else rounded_score

    @staticmethod
    def combine_flexible_dates(dates: list['FlexibleDate']) -> 'FlexibleDate':
        """Combines multiple flexible dates to find the most accurate representation of the event.

        Args:
            dates (list[FlexibleDate]): a list of FlexibleDates for a specific event

        Returns:
            FlexibleDate: the combined FlexibleDate that best represents the date of the event.
        """
        if len(dates) == 1:
            return dates[0]
        
        best_year = FlexibleDate._choose_best_value("likely_year", dates)
        remaining_dates = [date for date in dates if date.likely_year == best_year or date.likely_year is None]

        best_month = FlexibleDate._choose_best_value("likely_month", remaining_dates)
        remaining_dates = [date for date in remaining_dates if date.likely_month == best_month or date.likely_month is None]

        best_day = FlexibleDate._choose_best_value("likely_day", remaining_dates)

        return FlexibleDate(likely_year=best_year, likely_month=best_month, likely_day=best_day)

    @staticmethod
    def _choose_best_value(value_type: Literal["likely_year", "likely_month", "likely_day"], dates: list['FlexibleDate']) -> int | None:
        """Chooses the best value. Can compromise for a middle value.
        
        Args:
            value_type: the type of value to choose: likely_year, likely_month, or likely_day
            dates: a list of FlexibleDates for a specific event

        Returns:
            The best value
        """
        SIGNIFICANT_VALUE_DIFFERENCE = 3
        SIGNIFICANT_FREQUENCY_GAP = 0.25
        
        frequencies_and_specificities = FlexibleDate._build_frequency_map(value_type, dates)
        if len(frequencies_and_specificities) == 0:
            return None
            
        best_frequency_init_val = max(frequencies_and_specificities, key=lambda x: (x["frequency"]))
        most_frequent_values = [x for x in frequencies_and_specificities if x["frequency"] == best_frequency_init_val["frequency"] and x["specificity"] >= best_frequency_init_val["specificity"]]
        most_frequent_value = sorted(most_frequent_values, key=lambda x: x["attribute"])[(len(most_frequent_values) - 1) // 2]

        best_specificity_init_val = max(frequencies_and_specificities, key=lambda x: (x["specificity"], x["frequency"]))
        most_specific_values = [x for x in frequencies_and_specificities if x["specificity"] == best_specificity_init_val["specificity"] and x["frequency"] >= best_specificity_init_val["frequency"]]
        most_specific_value = sorted(most_specific_values, key=lambda x: x["attribute"])[(len(most_specific_values) - 1) // 2]

        difference = abs(most_specific_value["attribute"] - most_frequent_value["attribute"])

        best_value = most_specific_value
        if most_specific_value["frequency"] < most_frequent_value["frequency"] * SIGNIFICANT_FREQUENCY_GAP and difference > SIGNIFICANT_VALUE_DIFFERENCE:
            best_value = most_frequent_value

        return best_value["attribute"]
            
        

    @staticmethod
    def _build_frequency_map(attribute: Literal["likely_year", "likely_month", "likely_day"], dates: list['FlexibleDate']) -> list[dict[str, int]]:
        """Builds a frequency map for a given attribute.
        
        Args:
            attribute: the attribute to build the frequency map for: likely_year, likely_month, or likely_day
            dates: a list of FlexibleDates for a specific event

        Returns:
            List of dictionaries representing the frequency and specificity of each value
            [{"attribute": attribute, "frequency": frequency, "specificity": specificity}, ...]
        """
        frequency_map = {}
        specificity_map = {}
        for date in dates:
            attr = getattr(date, attribute)
            if attr is None: continue

            date_specificity = len(repr(date).split('-'))

            if attr not in frequency_map:
                frequency_map[attr] = 1
                specificity_map[attr] = date_specificity
            else:
                known_specificity = specificity_map[attr]
                if date_specificity > known_specificity:
                    specificity_map[attr] = date_specificity

                frequency_map[attr] += 1

        frequencies_and_specificities = [{"attribute": attribute, "frequency": frequency_map[attribute], "specificity": specificity_map[attribute]} for attribute in frequency_map.keys()]
        return frequencies_and_specificities


    @staticmethod
    def create_flexible_date_from_formal_date(formal_date: str) -> 'FlexibleDate':
        """Creates a FlexibleDate object from a formal date string.
        
        Args:
            formal_date (str): an EDTF (Extended Date/Time Format) string
        
        Raises:
            ValueError: raised if input is not a valid EDTF (Extended Date/Time Format) string  
            
        Returns:
            FlexibleDate: the FlexibleDate object parsed from the EDTF date format string
        """
        if not isinstance(formal_date, str):
            raise ValueError('formal_date must be a string') # should never happen
        
        try:
            modifier = None
            if ('A' in formal_date):
                modifier = FlexibleDate.DateModifier.ABOUT
            cleaned_date = formal_date.replace('A', '')
            # Remove '+' signs which aren't standard EDTF
            cleaned_date = cleaned_date.replace('+', '')
            # Remove time and timezone info (e.g., T00:00:00Z) to keep only the date
            cleaned_date = re.sub(r'T\d{2}:\d{2}:\d{2}Z?', '', cleaned_date)  
            # Remove repetition info (e.g. R; /R10; R10/)
            cleaned_date = re.sub(r'/?R\d*/?', '', cleaned_date)
            # Remove duration info (e.g. P; /P12Y; P/)
            cleaned_date = re.sub(r'/?P\w*/?', '', cleaned_date)

            # Check if includes syntax for after or before (e.g. 1900/; /1900; 1900/2000)
            has_after = re.search(r'\d+/', cleaned_date) is not None
            has_before = re.search(r'/-?\d+', cleaned_date) is not None
            if (has_after and not has_before):
                modifier = FlexibleDate.DateModifier.AFTER
            if (has_before and not has_after):
                modifier = FlexibleDate.DateModifier.BEFORE
            # Remove leading and trailing '/'
            cleaned_date = re.sub(r'^/', '', cleaned_date)
            cleaned_date = re.sub(r'/$', '', cleaned_date)
            
            lower_date, upper_date = _parse_edtf_bounds_or_raise(cleaned_date)

            cleaned_parts = [x for x in cleaned_date.split('-') if x != '']

            likely_year = lower_date.tm_year if lower_date.tm_year != 9999 else None
            likely_month = lower_date.tm_mon if lower_date.tm_mon != 1 or len(cleaned_parts) > 1 else None
            likely_day = lower_date.tm_mday if lower_date.tm_mday != 1 or len(cleaned_parts) > 2 else None

            if upper_date is not None:
                [start_part, end_part] = cleaned_date.split('/')

                is_year_range = _is_year_range(start_part, end_part, lower_date, upper_date)
                is_month_range = _is_month_range(start_part, end_part, lower_date, upper_date)


                if is_year_range:
                    likely_month = None
                    likely_day = None
                
                elif is_month_range:
                    likely_day = None
            
            return FlexibleDate(likely_year=likely_year, likely_month=likely_month, likely_day=likely_day, modifier=modifier)
            
        except Exception as e:
            raise ValueError(f'Unable to parse EDTF string "{formal_date}": {str(e)}')

    @staticmethod
    def create_flexible_date(likely_date:str|None) -> 'FlexibleDate':
        """Parses a string (or None) to create a FlexibleDate object. Attempts 
        to parse international format first, then American format, then European.

        Args:
            likely_date (str | None): the input

        Raises:
            ValueError: raised if input not str or None

        Returns:
            FlexibleDate: the FlexibleDate object parsed from the input string
        """    
        # validate input
        if likely_date is None or likely_date.strip() == "":
            return FlexibleDate(likely_day=None, likely_month=None, likely_year=None, modifier=None)

        fast_date = _parse_common_text_date(likely_date)
        if fast_date is not None:
            return fast_date

        try:
            return FlexibleDate.create_flexible_date_from_formal_date(likely_date)
        except ValueError:
            pass
        
        # Defaults
        likely_day = None
        likely_month = None
        likely_year = None

        # Get modifier from text
        modifier = _get_modifier(likely_date)

        # Overwrite default dates if data is found
        parsed_date, num_fields = _get_cleaned_date_and_num_fields(likely_date)
        if num_fields >= 1:
            if parsed_date.year != 9999:
                likely_year = parsed_date.year
        if num_fields >= 2:
            likely_month = parsed_date.month
        if num_fields == 3:
            likely_day = parsed_date.day
        # Initializing and return the fd
        try:
            fd = FlexibleDate(likely_day=likely_day, likely_month=likely_month, likely_year=likely_year, modifier=modifier)
        except:
            fd = FlexibleDate(likely_day=None, likely_month=None, likely_year=None, modifier=None)
        return fd

_MONTH_NUMBERS = {
    name: number
    for number, full_name in enumerate(
        ['january', 'february', 'march', 'april', 'may', 'june', 'july',
         'august', 'september', 'october', 'november', 'december'], start=1)
    for name in (full_name, full_name[:3])
}
_MONTH_NUMBERS['sept'] = 9
_DAY_MONTH_YEAR = re.compile(r'(\d{1,2}) ([a-z]{3,9})\.? (\d{4})')
_MONTH_DAY_YEAR = re.compile(r'([a-z]{3,9})\.? (\d{1,2}),? (\d{4})')
_MONTH_YEAR = re.compile(r'([a-z]{3,9})\.?,? (\d{4})')
_UPPERCASE_AFTER_FIRST = re.compile(r'[A-Za-z][A-Z]')

def _parse_common_text_date(text: str) -> 'FlexibleDate | None':
    """Parses the most common written date shapes without the slow generic pipeline:
    "12 Mar 1850", "Mar 12, 1850" and "March 1850" (any case, 3-letter or full month name).
    Anything else, or anything that isn't a valid calendar date, returns None so the caller
    falls back to the full parser.

    Args:
        text (str): the date string

    Returns:
        FlexibleDate | None: the parsed date, or None if the text is not one of these shapes
    """
    if _UPPERCASE_AFTER_FIRST.search(text):
        return None
    normalized = ' '.join(text.lower().split())
    match = _DAY_MONTH_YEAR.fullmatch(normalized)
    if match:
        day, month, year = int(match.group(1)), _MONTH_NUMBERS.get(match.group(2)), int(match.group(3))
    elif (match := _MONTH_DAY_YEAR.fullmatch(normalized)):
        month, day, year = _MONTH_NUMBERS.get(match.group(1)), int(match.group(2)), int(match.group(3))
    elif (match := _MONTH_YEAR.fullmatch(normalized)):
        month, day, year = _MONTH_NUMBERS.get(match.group(1)), None, int(match.group(2))
    else:
        return None
    if month is None or year < 1000 or year == 9999: 
        return None
    if day is not None and not 1 <= day <= _days_in_month(year, month):
        return None
    try:
        return FlexibleDate(likely_year=year, likely_month=month, likely_day=day)
    except Exception:
        return None

def _get_modifier(date: str) -> FlexibleDate.DateModifier | None:
    """Parses the beginning of a string for a possible date modifier.

    Args:
        date (str): the string containing the date and possible modifier to parse
    
    Returns:
        FlexibleDate.DateModifier | None: the DateModifier or None if not found
    """
    normalized_date = date.strip().lower()

    ABOUT_ALIASES = {"about", "abt", "circa", "cir ", "cir.", "ca.", "ca ", "c.", 
        "late", "early", "approx ", "approx. ", "approximately",
        "estimated", "cal ", "cal.", "calc ", "calc.",
        "calculated", "say", "around", "sometime in"}
    BEFORE_ALIASES = {"before", "bef ", "bef.", "prior", "pre ", "earlier", 
        "no later than", "not later than", "ante ", "previous to", 
        "by", "sometime before"}
    AFTER_ALIASES = {"after", "aft ", "aft.", "following", "later than", 
        "subsequent to", "since", "post", "not before", "sometime after"}

    modifier = None
    if any(normalized_date.startswith(alias) for alias in ABOUT_ALIASES):
        modifier = FlexibleDate.DateModifier.ABOUT
    if any(normalized_date.startswith(alias) for alias in BEFORE_ALIASES):
        modifier = FlexibleDate.DateModifier.BEFORE
    if any(normalized_date.startswith(alias) for alias in AFTER_ALIASES):
        modifier = FlexibleDate.DateModifier.AFTER

    return modifier

def _choose_most_resonable_value(values: list[Optional[int]]) -> int | None:
    """Chooses the best value. Can compromise for a middle value.

    Args:
        values (list[Optional[int]]): either a list of the years, a list of the months, or a list of the days

    Returns:
        int: the chosen year, month, or day
    """        
    filtered_values = [v for v in values if v is not None]
    if not filtered_values:
        return None
    counter = Counter(filtered_values)
    total_count = sum(counter.values())
    scores = {}
    for value, count in counter.items():
        confidence = count / total_count
        for other_value, other_count in counter.items():
            if value != other_value:
                confidence += 1.2 * (other_count / total_count) / (1 + abs(value - other_value))
        scores[value] = confidence
    return max(scores, key=scores.get)

class _DateBound(NamedTuple):
    """Lightweight stand-in for the struct_time values returned by edtf."""
    tm_year: int
    tm_mon: int
    tm_mday: int

_SIMPLE_EDTF_DATE = re.compile(r'(-?\d{4})(?:-(\d{2})(?:-(\d{2}))?)?')
_NON_EDTF_CHAR = re.compile(r'[^0-9XYESTZ\-/.,:?~%\[\]{}+\s]')
_MAX_DAY_IN_MONTH = {2: 29, 4: 30, 6: 30, 9: 30, 11: 30}
_NUMERIC_ONLY = re.compile(r'[0-9\-/ .]+')
_PLAUSIBLE_NUMERIC_EDTF_PART = re.compile(r'-?[0-9]{4}(?:-[0-9]{2}){0,2}')

def _is_plausible_numeric_edtf_part(part:str) -> bool:
    """Checks whether one side of a '/' in a digits-only string could be valid EDTF.

    Args:
        part (str): one side of an interval (or the whole string if it isn't an interval)

    Returns:
        bool: True for YYYY, YYYY-MM, YYYY-MM-DD (optionally negative), or an open end ('' or '..'),
            ignoring whitespace
    """
    part = ''.join(part.split())  # edtf skips whitespace between tokens, e.g. '1850 - 21'
    return part in ('', '..') or _PLAUSIBLE_NUMERIC_EDTF_PART.fullmatch(part) is not None

def _days_in_month(year:int, month:int) -> int:
    """Returns the number of days in a month using the proleptic Gregorian calendar.

    Args:
        year: year
        month: month

    Returns:
        the number of days in a month using the proleptic Gregorian calendar.
    """
    if month == 2:
        return 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28
    return _MAX_DAY_IN_MONTH.get(month, 31)

def _parse_simple_edtf_bounds(part:str) -> tuple[_DateBound, _DateBound] | None:
    """Parses a level 0 EDTF date (YYYY, YYYY-MM, YYYY-MM-DD) into its lower and upper bounds.

    Args:
        part (str): a single EDTF date (not an interval)

    Returns:
        tuple[_DateBound, _DateBound] | None: the lower and upper bounds, or None if the
            string is not a simple date and should be handled by the full edtf parser
    """
    match = _SIMPLE_EDTF_DATE.fullmatch(part)
    if match is None:
        return None
    year_str, month_str, day_str = match.groups()
    if year_str == '-0000':
        return None
    year = int(year_str)
    if month_str is None:
        return _DateBound(year, 1, 1), _DateBound(year, 12, 31)
    month = int(month_str)
    if not 1 <= month <= 12:
        return None
    if day_str is None:
        return _DateBound(year, month, 1), _DateBound(year, month, _days_in_month(year, month))
    day = int(day_str)
    # edtf allows Feb 29 in any year, so validate against the max days instead of the calendar
    if not 1 <= day <= _MAX_DAY_IN_MONTH.get(month, 31):
        return None
    return _DateBound(year, month, day), _DateBound(year, month, day)

@lru_cache(maxsize=4096)
def _parse_edtf_bounds_cached(cleaned_date:str) -> tuple[tuple[_DateBound, _DateBound | None] | None, str]:
    """Caches _parse_edtf_bounds results, including failures. lru_cache does not cache
    exceptions, and failed edtf parses are the slowest, so failures are stored as messages.

    Args:
        cleaned_date (str): the EDTF string with modifiers, times, durations and repetitions removed

    Returns:
        (bounds, "") on success, or (None, error message) on failure
    """
    try:
        return _parse_edtf_bounds(cleaned_date), ""
    except Exception as e:
        return None, str(e)

def _parse_edtf_bounds_or_raise(cleaned_date:str) -> tuple[_DateBound, _DateBound | None]:
    """Cached version of _parse_edtf_bounds that raises ValueError with the original message on failure.

    Args:
        cleaned_date (str): the EDTF string with modifiers, times, durations and repetitions removed

    Raises:
        ValueError: if the string is not valid EDTF

    Returns:
        tuple[_DateBound, _DateBound | None]: the lower bound and, for intervals, the upper bound
    """
    bounds, error = _parse_edtf_bounds_cached(cleaned_date)
    if bounds is None:
        raise ValueError(error)
    return bounds

def _parse_edtf_bounds(cleaned_date:str) -> tuple[_DateBound, _DateBound | None]:
    """Gets the strict lower bound (and the upper bound for intervals) of an EDTF string.
    Simple dates and intervals are parsed directly since edtf's pyparsing grammar is slow;
    everything else falls back to edtf.

    Args:
        cleaned_date (str): the EDTF string with modifiers, times, durations and repetitions removed

    Raises:
        ValueError, EDTFParseException: raised if the string is not valid EDTF

    Returns:
        tuple[_DateBound, _DateBound | None]: the lower bound and, for intervals, the upper bound
    """
    parts = cleaned_date.split('/')
    if len(parts) <= 2:
        bounds = [_parse_simple_edtf_bounds(part) for part in parts]
        if None not in bounds:
            lower_date = bounds[0][0]
            upper_date = bounds[-1][1] if len(parts) == 2 else None
            return lower_date, upper_date

    if _NUMERIC_ONLY.fullmatch(cleaned_date) and not all(_is_plausible_numeric_edtf_part(part) for part in parts):
        raise ValueError('not a valid EDTF date')

    # Reject free text early since a failed edtf parse is nearly as slow as a successful one
    # (whitespace is allowed because pyparsing skips it between tokens)
    if '^' not in cleaned_date and _NON_EDTF_CHAR.search(cleaned_date):
        raise ValueError('contains characters not allowed in EDTF')

    edtf_obj = parse_edtf(cleaned_date)
    lower_date = _DateBound(*edtf_obj.lower_strict()[:3])
    upper_date = _DateBound(*edtf_obj.upper_strict()[:3]) if '/' in cleaned_date else None
    return lower_date, upper_date

def _is_year_range(start_part:str, end_part:str, lower_date:datetime, upper_date:datetime) -> bool:
    """Checks if the date is a year range.

    Args:
        start_part (str): the start part of the date
        end_part (str): the end part of the date
        lower_date (datetime): the lower date
        upper_date (datetime): the upper date

    Returns:
        bool: True if the date is a year range, False otherwise
    """
    return (
        (len(start_part) == 4 and 
        len(end_part) == 4 and 
        start_part.isdigit() and 
        end_part.isdigit()) 
        or 
        (lower_date.tm_mon == 1 and 
        upper_date.tm_mon == 12 and 
        lower_date.tm_year == upper_date.tm_year)
    )

def _is_month_range(start_part:str, end_part:str, lower_date:datetime, upper_date:datetime) -> bool:
    """Checks if the date is a month range.

    Args:
        start_part (str): the start part of the date
        end_part (str): the end part of the date
        lower_date (datetime): the lower date
        upper_date (datetime): the upper date

    Returns:
        bool: True if the date is a month range, False otherwise
    """
    get_upper_month_range = lambda month: 28 if month == 2 else 30 if month in [4, 6, 9, 11] else 31

    return (
        len(start_part) == 6 and 
        len(end_part) == 6 and
        lower_date.tm_year == upper_date.tm_year and
        lower_date.tm_mon == upper_date.tm_mon and
        lower_date.tm_mday == 1 and
        upper_date.tm_mday >= get_upper_month_range(upper_date.tm_mon)
    )

class AncientDateTime(BaseModel):
    """Represents an ancient date because datetime objects can't have negative years.
    """    
    year: int
    month: Optional[None] = None
    day: Optional[None] = None

def _get_cleaned_date_and_num_fields(date:str) -> tuple[datetime|AncientDateTime, int]:
    """Gets the best approximation of the proper datetime, and the number
    of fields within that datetime object that should actually be considered 
    when creating a FlexibleDate object.

    Args:
        date (str): the date input string

    Returns:
        tuple[datetime, int]: the datetime object and the num fields that should 
        be considered, as sometimes datetime might specify a specific day, but 
        no day was found in the object.
    """    
    # Simple Cleaning
    date = _clean_date(date)

    # Check if we are dealing with a date between 9999 BC to 99 AD
    if bool(re.match(r'^-?[0-9]{1,4}$', date)):
        return AncientDateTime(year=int(date)), 1
    
    # Attempt to parse using dateutil
    parsed_date, num_fields = _parse_with_date_util(date)
    if num_fields != 0:
        return parsed_date, num_fields

    # Glean any year, month, or day we can find
    year, month, day = glean_year_month_day(date)
    if year is None:
        return parsed_date, num_fields
    
    # Attempt to parse using dateutil using what we gleaned 
    date = f'{year} {month} {day}'.replace('None', '')
    parsed_date, num_fields = _parse_with_date_util(date)
    return parsed_date, num_fields

def _clean_date(date:str) -> str:
    """Cleans a date string.

    Args:
        date (str): the date string

    Returns:
        str: the cleaned date string
    """    
    date = unidecode(date)
    date = date.lower()
    date = date.strip()
    date = date.replace('pm', ' ')
    date = date.replace('am', ' ')
    if bool(re.match(r'^\-[0-9]{1,4}$', date)):
        date = date[1:]
        date = f'{date} bc'
    if len(date) > 9:
        date = re.sub(r'([01]?[0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]', ' ', date)
    if len(date) > 6:
        date = re.sub(r'([01]?[0-9]|2[0-3]):[0-5][0-9]', ' ', date)
    date = date.replace('/',' ')
    date = date.replace(',',' ')
    date = date.replace('.',' ')
    date = date.replace('"',' ')
    date = date.replace("'",' ')
    date = date.replace('-',' ')
    date = date.replace('_',' ')
    date = ' '.join(date.split())
    date = re.sub(r'[^\w\s]', ' ', date)
    date = date.replace('  ', ' ')
    date = re.sub(r'(?<=[a-zA-Z])(?=\d)|(?<=\d)(?=[a-zA-Z])', ' ', date) # Add spaces between letters and numbers to seperate them
    
    protected_words = ['bc', 'jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']
    date = re.sub(r'(' + '|'.join(protected_words) + r')', r' \1 ', date, flags=re.IGNORECASE) # Add spaces between all other substrings and the protected words
    date = re.sub(r'\b(?!\d|\b' + '|'.join(protected_words) + r'\b)\w+\b', '', date, flags=re.IGNORECASE) # Remove all substrings that are not protected word or number
    date = ' '.join(date.split())
    if bool(re.match(r'^[0-9]( bc)?$', date)):
        date = f'000{date}'
    elif bool(re.match(r'^[0-9]{2}( bc)?$', date)):
        date = f'00{date}'
    elif bool(re.match(r'^[0-9]{3}( bc)?$', date)):
        date = f'0{date}'
    if bool(re.match(r'[0-9]{1,4} bc', date)):
        date = f'-{date}'
    date = date.replace('bc', '')
    date = ' '.join(date.split())
    return date

_UNPARSED_DATE = parse('1-1-0001')  # returned when nothing can be parsed (datetimes are immutable)

def _parse_with_date_util(date:str) -> tuple[datetime, int]:
    """Tries to parse with dateutil.

    Args:
        date (str): the (possibly messy) date string

    Returns:
        tuple[datetime, int]: the parsed date, and the number of useful fields in the parsed date
    """    
    parsed_date = _UNPARSED_DATE
    num_fields = 0
    try:
        date = date.strip()
        if bool(re.match(r'^0{0,2}[0-9]{2}$', date)):
            raise ParserError('datetime.parser.parse does not work for years 0000 and 0099')
        if 'bc' in date:
            raise ParserError('datetime.parser.parse does not work for negative years')
        parsed_date = parse(date, default=datetime(9999, 1, 1))
        num_fields = len(date.split())
        if parsed_date.year == 9999:
            num_fields += 1
    except ParserError:
        pass
    return parsed_date, num_fields

def glean_year_month_day(text:str) -> tuple[str|None, str|None, str|None]:
    """Helper function for getCleanDateAndNumFields.

    Args:
        text (str): a string

    Returns:
        list[tuple[str|None, str|None, str|None]]: the options of year, month, day
    """

    months_as_ints = {
        "jan": 1,
        "feb": 2,
        "mar": 3,
        "apr": 4,
        "may": 5,
        "jun": 6,
        "jul": 7,
        "aug": 8,
        "sep": 9,
        "oct": 10,
        "nov": 11,
        "dec": 12,
    }

    valid_years = [match for match in re.findall(r'[-]?(?=(\d{4}))', text) if int(match) <= datetime.now().year] # overlapping 4 digits between 1000 and current year
    valid_years_and_instances = _get_strings_and_instances(valid_years)
    acceptable_combos = _get_acceptable_combos(text, valid_years_and_instances)
    key_func = lambda t: (
        sum(len(str(x)) for x in t if x is not None),  # Primary ranking: total characters in non-None elements
        sum(1 for x in t if x is not None)             # Secondary ranking: count of non-None elements
    )
    scores:dict[tuple[str|None, str|None, str|None], tuple[int, int]] = {option: key_func(option) for option in acceptable_combos}
    max_score = max(scores.values())
    best_options = [option for option, score in scores.items() if score == max_score]
    best_years = []
    best_months = []
    best_days = []

    for year, month, day in best_options:
        if year is not None:
            best_years.append(int(year))
        if month is not None:
            best_months.append(months_as_ints.get(month, month))
        if day is not None:
            best_days.append(int(day))
        
    best_year = str(_choose_most_resonable_value(best_years)) if best_years else None
    best_month = str(_choose_most_resonable_value(best_months)) if best_months else None
    best_day = str(_choose_most_resonable_value(best_days)) if best_days else None
    return (best_year, best_month, best_day)

def _get_acceptable_combos(text:str, valid_years_and_instances:list[tuple[str, int]]) -> set[tuple[str|None, str|None, str|None]]:
    """Gets the acceptable combos.

    Args:
        text (str): the text to search within
        valid_years_and_instances (list[tuple[str, int]]): the valid years and instances

    Returns:
        set[tuple[str|None, str|None, str|None]]: the acceptable combos
    """
    acceptable_combos = set()
    acceptable_combos.add((None, None, None))
    for year, i in valid_years_and_instances:
        # Add the acceptable year in case no valid months are found
        combo = (year, None, None)
        acceptable_combos.add(combo)

        # Find valid months (after removing year)
        text_a = _substitute_ith_isntance(text, year, ' ', i).strip().replace('  ', ' ')
        valid_months = _find_all_matches(text_a, [r'\b[1-9]\b', r'\b0[1-9]\b', r'\b1[0-2]\b', r'jan', r'feb', r'mar', r'apr', r'may', r'jun', r'jul', r'aug', r'sep', r'oct', r'nov', r'dec'])
        valid_months_and_instances = _get_strings_and_instances(valid_months)

        _add_month_and_day_combos(year, text_a, acceptable_combos, valid_months_and_instances)
    
    return acceptable_combos

def _add_month_and_day_combos(year:str, text_a:str, acceptable_combos:set[tuple[str|None, str|None, str|None]], valid_months_and_instances:list[tuple[str, int]]) -> None:
    """Adds the month and day combos to the acceptable combos.

    Args:
        year (str): the year
        text_a (str): the text to search within
        acceptable_combos (set[tuple[str|None, str|None, str|None]]): the acceptable combos
        valid_months_and_instances (list[tuple[str, int]]): the valid months and instances

    Returns:
        set[tuple[str|None, str|None, str|None]]: the acceptable combos
    """
    # Loop over valid months
    for month, i in valid_months_and_instances:
        # Add the acceptable year month combo in case no valid days are found
        combo = (year, month, None)
        acceptable_combos.add(combo)

        # Find valid days (after removing days)
        text_b = _substitute_ith_isntance(text_a, month, ' ', i).strip().replace('  ', ' ')
        valid_days = _find_all_matches(text_b, [r'\b[1-9]\b', r'\b0[1-9]\b', r'\b1[0-9]\b', r'\b2[0-9]\b', r'\b3[01]\b'])
        for day in valid_days:
            # Append date combo if valid
            combo = (year, month, day)
            try:
                parse(f'{year}-{month}-{day}')
                acceptable_combos.add(combo)
            except ParserError:
                pass

def _get_strings_and_instances(strings:list[str]) -> list[tuple[str, int]]:
    """Gets the strings and instances.

    Args:
        strings (list): input string

    Returns:
        list[tuple[str, int]]: the list of strings and instances
    """        
    count_dict = {}
    result = []
    for string in strings:
        if count_dict.get(string) is None:
            count_dict[string] = 0
        count_dict[string] += 1
        result.append((string, count_dict[string] - 1))
    return result

def _substitute_ith_isntance(text:str, pattern:str, replacement:str, i:int) -> str:
    """Replaces the ith instance of a substring and returns the full string.

    Args:
        text (str): the input full string
        pattern (str): the pattern we will use to find all instances of substring
        replacement (str): the replacement
        i (int): the specified instance to replace

    Returns:
        str: _description_
    """        
    def _replace_count(match:re.Match) -> str:
        """Finds the string to be replaced.

        Args:
            match (re.Match): the match object

        Returns:
            str: the string to replace
        """            
        nonlocal i
        if i == 0:
            i -= 1
            return replacement
        i -= 1
        return match.group(0)
    result = re.sub(pattern, _replace_count, text)
    return result

def _find_all_matches(string:str, regex_patterns:list) -> list:
    """Finds all matches of a regex pattern in a string.

    Args:
        string (str): the string to search within
        regex_patterns (list): the list of regex patterns

    Returns:
        list: the list of matches
    """        
    all_matches = []
    for pattern in regex_patterns:
        all_matches += re.findall(pattern, string, flags=re.IGNORECASE)
    return all_matches
