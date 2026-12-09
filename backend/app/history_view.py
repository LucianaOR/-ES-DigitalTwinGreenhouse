"""Redução do histórico para visualização, preservando extremos e lacunas."""
SIGNALS = ('temperature_c', 'air_humidity_pct', 'soil_left_pct', 'soil_right_pct', 'light_lux')


def history_view(records, buckets=200):
    rows = [{'received_at': r.received_at, **r.telemetry.as_dict()} for r in records]
    periods = []
    for row in rows:
        previous = periods[-1][-1] if periods else None
        gap = previous is None or (row['received_at'] - previous['received_at']).total_seconds() > 60 or row['device_id'] != previous['device_id']
        if previous and previous.get('boot_id') and row.get('boot_id'):
            gap = gap or row['boot_id'] != previous['boot_id'] or row['sample_seq'] != previous['sample_seq'] + 1
        if gap:
            periods.append([])
        periods[-1].append(row)
    selected = []
    if rows:
        first = rows[0]['received_at'].timestamp()
        duration = rows[-1]['received_at'].timestamp() - first
        for period in periods:
            groups = {}
            for row in period:
                index = min(buckets - 1, int((row['received_at'].timestamp() - first) / duration * buckets)) if duration else 0
                groups.setdefault(index, []).append(row)
            points = []
            for group in groups.values():
                chosen = {0, len(group)-1}
                for key in SIGNALS:
                    valid = [i for i, row in enumerate(group) if row.get(key) is not None]
                    if valid:
                        chosen.add(min(valid, key=lambda i: group[i][key]))
                        chosen.add(max(valid, key=lambda i: group[i][key]))
                    for i in range(1, len(group)):
                        if (group[i-1].get(key) is None) != (group[i].get(key) is None):
                            chosen.update((i-1, i))
                points.extend(group[i] for i in sorted(chosen))
            selected.append([{**r, 'received_at': r['received_at'].isoformat().replace('+00:00', 'Z')} for r in points])
    return {'periods': selected, 'count': len(rows), 'aggregated': len(rows) > sum(map(len, selected))}
