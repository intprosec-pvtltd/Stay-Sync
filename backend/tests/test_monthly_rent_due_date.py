import pytest
from fastapi import HTTPException
from main import monthly_rent_due_date


@pytest.mark.parametrize(
    'period,day,expected',
    [
        ('2027-01', 1, '2027-01-01'),
        ('2027-01', 15, '2027-01-15'),
        ('2027-01', 31, '2027-01-31'),
        ('2027-02', 31, '2027-02-28'),
        ('2028-02', 31, '2028-02-29'),
        ('2027-04', 31, '2027-04-30'),
        ('2027-12', 31, '2027-12-31'),
    ]
)
def test_monthly_due_date(period, day, expected):
    assert monthly_rent_due_date(period, day) == expected


@pytest.mark.parametrize(
    'period,day',
    [
        ('2027-13', 1),
        ('2027-00', 1),
        ('invalid', 1),
        ('2027-01', 0),
        ('2027-01', 32),
        ('2027-01', None),
    ]
)
def test_invalid_monthly_due_date(period, day):
    with pytest.raises(HTTPException) as error:
        monthly_rent_due_date(period, day)

    assert error.value.status_code == 422
