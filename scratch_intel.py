import sqlite3
conn = sqlite3.connect(r'G:\CoreBase\hardware.db')
cur = conn.cursor()

# All distinct Intel series
cur.execute("SELECT DISTINCT series, COUNT(*) as cnt FROM cpus WHERE brand='Intel' GROUP BY series ORDER BY series")
print("=== All Intel CPU series in DB ===")
for r in cur.fetchall():
    print(f"  [{r[1]:3d}]  {r[0]}")

# Check what form_factor values exist
cur.execute("SELECT DISTINCT form_factor, COUNT(*) FROM cpus WHERE brand='Intel' GROUP BY form_factor")
print("\n=== Intel form_factor distribution ===")
for r in cur.fetchall():
    print(f"  {r[0]}: {r[1]}")

# Check oldest CPUs
cur.execute("SELECT model, release_year, series FROM cpus WHERE brand='Intel' ORDER BY release_year ASC LIMIT 20")
print("\n=== Oldest Intel CPUs ===")
for r in cur.fetchall():
    print(f"  {r[0]}  ({r[1]})  [{r[2]}]")

# Check if any legacy Pentium/Core2/etc. exist
for keyword in ['Pentium', 'Core 2', 'Core2', 'Celeron', 'Atom', 'Xeon']:
    cur.execute("SELECT COUNT(*) FROM cpus WHERE brand='Intel' AND model LIKE ?", (f'%{keyword}%',))
    cnt = cur.fetchone()[0]
    print(f"\n  '{keyword}' models: {cnt}")

conn.close()
