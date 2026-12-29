"""Check each order using only the orders before it, then compare with the outcome.
Run: python backtest.py your_orders.csv"""
import sys
import pandas as pd
from risk import check, prepare

df = prepare(pd.read_csv(sys.argv[1], dtype=str))
rows = []
for i, r in df.iterrows():
    value = int(float(r.get('cost') or 0))
    level = check(df.iloc[:i], r['name'], r['phone'], r['email'], r['address'], value)[0]
    rows.append((level, r['status']))
t = pd.DataFrame(rows, columns=['predicted', 'actual'])
print(pd.crosstab(t['predicted'], t['actual'], margins=True))
