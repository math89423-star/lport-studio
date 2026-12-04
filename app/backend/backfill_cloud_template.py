"""Backfill template info for existing cloud tasks."""
import json, sqlite3, os

DB = os.path.join(os.path.dirname(__file__) or '.', 'instance', 'lport_desktop.db')
db = sqlite3.connect(DB)

# Get cloud templates
cur = db.execute("SELECT id, name, task_type FROM workflow_templates WHERE engine_scope='cloud'")
templates = {r[2]: r for r in cur}  # task_type -> row
print(f'Cloud templates: {[(r[1], r[2]) for r in templates.values()]}')

# Default: txt2img cloud template for text-to-image tasks
default_tpl = templates.get('txt2img')

# Find cloud tasks without template info
cur = db.execute("SELECT id, task_type, params FROM task_logs WHERE engine_type='cloud' AND is_deleted=0")
updated = 0
for tid, task_type, params_str in cur:
    params = json.loads(params_str) if params_str else {}

    # Skip if already has template_id
    if params.get('template_id'):
        continue

    # Match cloud template by task_type
    tpl = templates.get(task_type) or default_tpl
    if tpl:
        params['template_id'] = tpl[0]
        params['template_name'] = tpl[1]
        db.execute('UPDATE task_logs SET params=? WHERE id=?',
                   (json.dumps(params, ensure_ascii=False), tid))
        updated += 1
        print(f'  {tid[:16]}... → {tpl[1]}')

db.commit()
db.close()
print(f'\nUpdated {updated} cloud tasks. Done.')
