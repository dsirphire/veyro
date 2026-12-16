import argparse,getpass
from storage import Store,Path
p=argparse.ArgumentParser(description='Generate signed encrypted master from original Shiprocket CSV');p.add_argument('csv');p.add_argument('output');p.add_argument('--home');a=p.parse_args();s=Store(a.home) if a.home else Store();
if not s.profile.exists():raise SystemExit('Create admin account in Pre Dispatch first')
s.login(getpass.getpass('Admin password: '));s.require(True)
if s.cache.exists() and not s.master:raise SystemExit('Existing encrypted master could not be loaded; refusing to overwrite')
n=s.import_csv(a.csv,Path(a.output));print(f'{n:,} shipment records; encrypted master saved to {a.output}')
