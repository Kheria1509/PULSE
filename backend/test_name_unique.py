import sqlite3

conn = sqlite3.connect('pulse.db')
cur = conn.cursor()

print('=== All patients ===')
cur.execute('SELECT patient_id, name, email FROM patients ORDER BY name')
rows = cur.fetchall()
for r in rows:
    print(f'  {r[0]:<20} | {r[1]:<25} | {r[2]}')

print()
print('=== Duplicate name check (case-insensitive) ===')
cur.execute('SELECT LOWER(name), COUNT(*) as cnt FROM patients GROUP BY LOWER(name) HAVING cnt > 1')
dupes = cur.fetchall()
if dupes:
    for d in dupes:
        print(f'  DUPLICATE name: {d[0]!r}  appears {d[1]}x')
else:
    print('  No duplicate names found in current DB.')

print()
print('=== Schema: is name UNIQUE? ===')
cur.execute('PRAGMA table_info(patients)')
cols = cur.fetchall()
for c in cols:
    pk = 'PK' if c[5] else ''
    nn = 'NOT NULL' if c[3] else ''
    print(f'  {c[1]:<22} {c[2]:<10} {nn:<10} {pk}')

print()
print('=== Unique indexes on patients ===')
cur.execute("PRAGMA index_list('patients')")
indexes = cur.fetchall()
for idx in indexes:
    is_unique = 'UNIQUE' if idx[2] else 'non-unique'
    cur.execute(f"PRAGMA index_info('{idx[1]}')")
    cols_in_idx = [row[2] for row in cur.fetchall()]
    print(f'  {idx[1]:<40} {is_unique}  columns={cols_in_idx}')

conn.close()
print()
print('CONCLUSION:')
print('  name has NO unique constraint — intentional.')
print('  Fix applied in main.py: ambiguous name lookups now return HTTP 409')
print('  with a clear message to use Patient ID instead.')
