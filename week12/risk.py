"""Rule-based COD order risk check. No LLM: every point has a written reason."""
import re

ALIASES = {'name': ['name', 'customer_name', 'customer'],
           'phone': ['phone', 'contact', 'contact_number', 'phone_number', 'mobile'],
           'email': ['email', 'email_address'],
           'address': ['address', 'shipping_address'],
           'status': ['status', 'order_status', 'history', 'outcome']}
DISPOSABLE = {'mailinator.com', 'tempmail.com', '10minutemail.com', 'yopmail.com', 'guerrillamail.com'}


def phone(p):
    """Return 92XXXXXXXXXX for a Pakistani mobile number, else ''."""
    d = re.sub(r'\D', '', str(p or '').strip().removesuffix('.0'))
    m = re.fullmatch(r'(?:0092|92|0)?(3\d{9})', d)
    return '92' + m.group(1) if m else ''


def norm(s):
    return ' '.join(re.sub(r'[^\w\s]', ' ', str(s or '').lower()).split())


def prepare(df):
    """Rename columns to standard names and add matching keys."""
    cols = {c.strip().lower().replace(' ', '_'): c for c in df.columns}
    out = df.copy()
    for std, names in ALIASES.items():
        found = next((cols[n] for n in names if n in cols), None)
        out[std] = df[found].fillna('').astype(str).str.strip() if found else ''
    out['_phone'] = out['phone'].map(phone)
    out['_email'] = out['email'].str.lower()
    out['_address'] = out['address'].map(norm)
    out['_status'] = out['status'].str.lower()
    out['_name'] = out['name'].map(norm)
    if 'reason' in cols:  # a fake address or number counts as a fake order
        fake = df[cols['reason']].fillna('').str.lower().str.contains('fake')
        out.loc[fake, '_status'] = 'fake'
    return out


def history(df, ph, email, name='', address=''):
    mask = (df['_phone'].eq(phone(ph)) & df['_phone'].ne('')) | \
           (df['_email'].eq(email.strip().lower()) & df['_email'].ne('')) | \
           (df['_name'].eq(norm(name)) & df['_address'].eq(norm(address)) & df['_address'].ne(''))
    return df[mask]


def check(df, name, ph, email, address, value):
    past = history(df, ph, email, name, address)
    score, why = 0, []

    def add(points, reason):
        nonlocal score
        score += points
        why.append(f'{reason} ({points:+d})')

    s = past['_status']
    fake = int(s.str.contains('fake').sum())
    refused = int(s.str.contains('refus').sum())
    returned = int(s.str.contains('return').sum())
    cancelled = int(s.str.contains('cancel').sum())
    delivered = int(s.str.fullmatch('delivered|completed').sum())
    known = fake + refused + returned + cancelled + delivered

    if not known:
        add(20, 'New customer or no recorded outcome')
    else:
        bad = fake + refused + 0.5 * (returned + cancelled)
        if fake:
            add(40, f'{fake} past fake order(s)')
        if bad:
            add(round(70 * bad / known), f'Past: {refused} refused, {returned} returned, '
                f'{cancelled} cancelled, {fake} fake, {delivered} delivered')
        elif delivered >= 2:
            add(-15, f'{delivered} delivered orders, no problems')

    if not phone(ph):
        add(60, 'Phone is not a valid Pakistani mobile number')
    if email.strip():
        if not re.fullmatch(r'[\w.+-]+@[\w-]+(\.[\w-]+)+', email.strip()):
            add(10, 'Email format is wrong')
        elif email.strip().lower().split('@')[1] in DISPOSABLE:
            add(20, 'Temporary email service')
    a = norm(address)
    if len(a.split()) < 4 or not re.search(r'\d', a):
        add(30, 'Address is incomplete (needs house/shop number, street, area, city)')
    n = norm(name)
    if len(n) < 3 or re.search(r'\d|\b(test|abc|xyz|asdf)\b', n):
        add(30, 'Name looks unreal')
    if value >= 5000:
        add(10, 'High-value order (PKR 5,000 or more)')

    others = set(past['name'].map(norm)) - {n, ''}
    if others:
        add(15, 'Same phone/email was used with another name')
    same_addr = df[df['_address'].eq(a) & df['_phone'].ne(phone(ph))]
    if a and same_addr['_status'].str.contains('fake|refus').any():
        add(20, 'Another number had a fake/refused order at this address')

    score = max(0, min(score, 100))
    level = 'Risky' if score >= 60 else 'Medium risk' if score >= 30 else 'OK'
    return level, score, why, past
