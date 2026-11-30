import sqlite3
conn = sqlite3.connect(r'G:\CoreBase\hardware.db')
cur = conn.cursor()

# Check 13th gen i7 mobile CPUs
cur.execute("SELECT model, form_factor FROM cpus WHERE brand='Intel' AND series LIKE '%13th%i7%' ORDER BY model")
print("--- 13th Gen Intel i7 CPUs ---")
for r in cur.fetchall():
    print(f"  {r[0]}  ({r[1]})")

# Check if 13645HX specifically exists
cur.execute("SELECT COUNT(*) FROM cpus WHERE model LIKE '%13645%'")
print(f"\n13645HX count: {cur.fetchone()[0]}")

# Check what 13th gen mobile i7 HX exist
cur.execute("SELECT model FROM cpus WHERE brand='Intel' AND model LIKE '%13%HX%' AND model LIKE '%i7%' ORDER BY model")
print("\n--- 13th Gen i7 HX ---")
for r in cur.fetchall():
    print(f"  {r[0]}")

# Check NVIDIA GPU model list
cur.execute("SELECT model, series, form_factor FROM gpus WHERE brand='NVIDIA' ORDER BY series, model")
print("\n--- All NVIDIA GPUs ---")
for r in cur.fetchall():
    print(f"  {r[0]}  |  {r[1]}  |  {r[2]}")

conn.close()
