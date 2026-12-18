"""Short stay capacity and money rules; amounts are integer paise."""
from datetime import timedelta

def free_beds(capacity, arrival, departure, reservations, dirty=0, today=None):
    """Minimum free places over every requested night. Exclusive bookings consume all places."""
    if departure <= arrival: return 0
    remaining = max(0, capacity-dirty)
    day = arrival
    while day < departure:
        used = sum(capacity if not shared else guests for start,end,guests,shared,overdue in reservations if start <= day and (day < end or overdue))
        remaining = min(remaining,max(0,capacity-dirty-used))
        day += timedelta(days=1)
    return remaining

def quote(n, guests, food, nightly, weekly, meal, deposit, shared=False):
    if n<0 or guests<1: raise ValueError('Invalid stay')
    lodging=(n//7*min(weekly or nightly*7,nightly*7)+n%7*nightly)*(guests if shared else 1)
    return lodging + (n*guests*meal if food else 0) + deposit

def extension_charge(old_n,new_n,guests,food,nightly,weekly,meal,shared=False,extra_meals=False):
    if new_n<=old_n: raise ValueError('Invalid extension')
    # Preserve previously agreed charges; extra days use agreed daily rate, not a retroactive weekly discount.
    return (new_n-old_n)*(nightly*(guests if shared else 1)+meal*guests*int(food or extra_meals))
