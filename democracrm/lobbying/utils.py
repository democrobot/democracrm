from datetime import datetime, timedelta

def get_first_monday_of_year(year):
    """
    Calculates the first Monday of a given year.
    """
    # Start with the first day of the year
    first_day_of_year = datetime(year, 1, 1)

    # Calculate the offset to the next Monday
    # weekday() returns 0 for Monday, 1 for Tuesday, ..., 6 for Sunday
    # If first_day_of_year is Monday (0), offset is 0
    # If first_day_of_year is Tuesday (1), offset is 6 (to get to next Monday)
    # The formula (7 - first_day_of_year.weekday()) % 7 calculates this correctly.
    # For example, if it's Tuesday (1), (7 - 1) % 7 = 6
    # If it's Monday (0), (7 - 0) % 7 = 0
    days_until_monday = (7 - first_day_of_year.weekday()) % 7

    # Add the calculated offset to get the first Monday
    first_monday = first_day_of_year + timedelta(days=days_until_monday)

    return first_monday
