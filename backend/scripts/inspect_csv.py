from pathlib import Path
import pandas as pd

# Get the folder where this script lives, go up one level, then into data/
script_dir = Path(__file__).resolve().parent
file_path = script_dir.parent / 'data' / 'processed' / 'training_table.csv'

# Read the CSV using the absolute path
df = pd.read_csv(file_path)

# The actual question: for rows with meaningful greening, what did LST really do?
greening_rows = df[df['delta_ndvi'] > 0.03].sort_values(
    'delta_ndvi', ascending=False
)
print(greening_rows[['ward_id', 'delta_ndvi', 'delta_lst']].to_string())

print('\n--- Summary ---')
print(f'Rows with delta_ndvi > 0.03: {len(greening_rows)}')
print(
    f"Of those, rows where delta_lst was also positive (warming): {(greening_rows['delta_lst'] > 0).sum()}"
)
print(
    f"Of those, rows where delta_lst was negative (cooling): {(greening_rows['delta_lst'] < 0).sum()}"
)

# Also check the correlation across the WHOLE dataset, not just the greening subset
print(
    f"\nOverall correlation between delta_ndvi and delta_lst: {df['delta_ndvi'].corr(df['delta_lst']):.4f}"
)