import sqlite3
conn = sqlite3.connect(r'G:\CoreBase\hardware.db')
cur = conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in cur.fetchall()]
print("Tables:", tables)
for t in tables:
    cur.execute(f"SELECT COUNT(*) FROM [{t}]")
    cnt = cur.fetchone()[0]
    cur.execute(f"PRAGMA table_info([{t}])")
    cols = [r[1] for r in cur.fetchall()]
    print(f"\n{t} ({cnt} rows): {cols}")

# Check Intel CPUs
cur.execute("SELECT DISTINCT series, form_factor FROM cpus WHERE brand='Intel' ORDER BY series")
print("\n--- Intel CPU series/form_factor ---")
for r in cur.fetchall():
    print(r)

# Check for HX suffix CPUs
cur.execute("SELECT model FROM cpus WHERE model LIKE '%HX%' ORDER BY model")
hx = cur.fetchall()
print(f"\n--- HX CPUs ({len(hx)}) ---")
for r in hx:
    print(r[0])

# Check NVIDIA GPUs  
cur.execute("SELECT DISTINCT series FROM gpus WHERE brand='NVIDIA' ORDER BY series")
print("\n--- NVIDIA GPU series ---")
for r in cur.fetchall():
    print(r[0])

# Check for compute/datacenter GPUs
cur.execute("SELECT model FROM gpus WHERE model LIKE '%H100%' OR model LIKE '%H200%' OR model LIKE '%A100%' OR model LIKE '%H800%'")
compute = cur.fetchall()
print(f"\n--- Compute GPUs (H100/H200/A100) ({len(compute)}) ---")
for r in compute:
    print(r[0])

conn.close()
