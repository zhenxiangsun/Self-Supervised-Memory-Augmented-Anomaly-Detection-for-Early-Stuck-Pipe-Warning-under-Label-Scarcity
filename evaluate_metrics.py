#!/usr/bin/env python3
"""Independent evaluation of exported E-AMSL alarm records (no model code)."""
import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path
from openpyxl import load_workbook

DT = 4  # seconds
H_ASSOC = 300  # seconds
WARMUP = 124  # 125-sample causal window: first 124 rows are not valid origins
DATASETS = ('TSPP2', 'TSPP3')


def ratio(a, b):
    return a / b if b else None


def read_records(path, dataset):
    """Read the four columns for one sequence; ignore only trailing blank padding."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = iter(book['Prediction'].values)
        header = next(rows)
        names = [f'{dataset} Time', f'{dataset}专家标注',
                 f'{dataset} Original_Alarm', f'{dataset} Prediction']
        indices = [header.index(name) for name in names]
        records = []
        padding = False
        for line, row in enumerate(rows, 2):
            vals = tuple(row[i] for i in indices)
            if all(v is None for v in vals):
                padding = True
                continue
            if padding or any(v is None for v in vals):
                raise ValueError(f'{dataset}: missing/interior padding at Excel row {line}')
            stamp, label, original, final = vals
            if not isinstance(stamp, datetime):
                raise ValueError(f'{dataset}: invalid timestamp at Excel row {line}')
            if label not in (0, 1, 2) or original not in (0, 1, 2) or final not in (0, 1):
                raise ValueError(f'{dataset}: unexpected label/alarm code at Excel row {line}')
            # Export convention: 1 = retained alarm, 2 = suppressed candidate.
            if int(original == 1) != final:
                raise ValueError(f'{dataset}: original/final alarm codes disagree at row {line}')
            records.append((stamp, int(label), int(original), int(final)))
        if not records:
            raise ValueError(f'{dataset}: no records')
        return records
    finally:
        book.close()


def evaluation_timestamps(records):
    """Return timestamps and provenance; never silently bridge inconsistent minute data."""
    source = [r[0] for r in records]
    if all(t.second == 0 and t.microsecond == 0 for t in source):
        # The spreadsheet stores minute-truncated timestamps. Search every possible
        # integer second offset that reproduces ALL recorded minute labels.
        start = source[0]
        offsets = [o for o in range(60) if all(
            (start + timedelta(seconds=o + DT * i)).replace(second=0, microsecond=0) == t
            for i, t in enumerate(source))]
        if not offsets:
            raise ValueError('Minute timestamps are inconsistent with continuous 4 s sampling; '
                             'obtain original second-resolution timestamps before evaluation.')
        # Earliest feasible phase, explicitly a reconstruction, not a measured timestamp.
        times = [start + timedelta(seconds=offsets[0] + DT * i) for i in range(len(source))]
        return times, f'reconstructed (continuous 4 s; feasible initial offsets: {offsets} s)'
    return source, 'recorded timestamps'


def segment_ids(times):
    """Recording discontinuities split both reference events and alarm episodes."""
    segments = [0]
    for prev, now in zip(times, times[1:]):
        delta = (now - prev).total_seconds()
        segments.append(segments[-1] + int(delta <= 0 or delta > DT))
    return segments


def episodes(binary, segments):
    """Maximal contiguous positive runs, inclusive endpoints; no gap merging."""
    runs = []
    start = None
    for i, positive in enumerate(binary):
        if start is not None and (not positive or segments[i] != segments[i - 1]):
            runs.append((start, i - 1))
            start = None
        if positive and start is None:
            start = i
    if start is not None:
        runs.append((start, len(binary) - 1))
    return runs


def evaluate(times, labels, alarms):
    """Window metrics and onset-based event association (Sections 4.6.1–4.6.2)."""
    if not (len(times) == len(labels) == len(alarms)) or not times:
        raise ValueError('Empty or misaligned evaluation arrays')
    tp = sum(g == 1 and a == 1 for g, a in zip(labels, alarms))
    fp = sum(g == 0 and a == 1 for g, a in zip(labels, alarms))
    fn = sum(g == 1 and a == 0 for g, a in zip(labels, alarms))
    tn = sum(g == 0 and a == 0 for g, a in zip(labels, alarms))
    segments = segment_ids(times)
    events = episodes(labels, segments)
    alarms_ep = episodes(alarms, segments)
    assigned = {}
    event_rows = []
    for event_id, (s, e) in enumerate(events, 1):
        eligible = [j for j, (a, b) in enumerate(alarms_ep)
                    if j not in assigned and segments[a] == segments[s]
                    and -H_ASSOC <= (times[a] - times[s]).total_seconds()
                    and times[a] <= times[e]]
        for j in eligible:
            assigned[j] = event_id
        lead = duration = None
        first_id = None
        if eligible:
            j = min(eligible, key=lambda k: times[alarms_ep[k][0]])
            a, b = alarms_ep[j]
            first_id = j + 1
            lead = (times[s] - times[a]).total_seconds()
            duration = (times[b] - times[a]).total_seconds() / 60
        event_rows.append(dict(event_id=event_id, event_start=times[s], event_end=times[e],
                               matched_episodes=len(eligible), earliest_alarm_id=first_id,
                               lead_s=lead, alarm_duration_min=duration))
    alarm_rows = []
    for j, (a, b) in enumerate(alarms_ep):
        alarm_rows.append(dict(alarm_id=j + 1, start=times[a], end=times[b],
                               positive_windows=b-a+1,
                               duration_min=(times[b]-times[a]).total_seconds()/60,
                               matched_event_id=assigned.get(j),
                               status='matched' if j in assigned else 'unmatched'))
    detected = [r for r in event_rows if r['matched_episodes']]
    unmatched = len(alarms_ep) - len(assigned)
    normal_hours = (tn + fp) * DT / 3600
    metrics = dict(windows=len(labels), TP=tp, FP=fp, FN=fn, TN=tn,
                   Precision=ratio(tp,tp+fp), Recall=ratio(tp,tp+fn),
                   F1=ratio(2*tp,2*tp+fp+fn), detected_events=len(detected),
                   total_events=len(events), ER=ratio(len(detected),len(events)),
                   alarm_episodes=len(alarms_ep), unmatched_episodes=unmatched,
                   normal_hours=normal_hours, FA_per_h=ratio(unmatched,normal_hours),
                   lead_s=ratio(sum(r['lead_s'] for r in detected),len(detected)),
                   alarm_duration_min=ratio(sum(r['alarm_duration_min'] for r in detected),len(detected)))
    return metrics, alarm_rows, event_rows


def write_csv(path, rows):
    if not rows:
        return
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', nargs='?', type=Path, help='Path to prediction workbook')
    parser.add_argument('--out-dir', type=Path, default=Path('evaluation_results'))
    args = parser.parse_args()
    if args.workbook is None:
        # Prefer the submission filename; accept the exact name of the audited attachment.
        args.workbook = next((p for p in (Path('E-AMSL_prediction.xlsx'),
                                         Path('E-AMSL_prediction(5).xlsx')) if p.exists()), None)
        if args.workbook is None:
            parser.error('Specify the path to E-AMSL_prediction.xlsx')
    args.out_dir.mkdir(parents=True, exist_ok=True)
    summary, alarms_all, events_all, piaf_all = [], [], [], []
    for dataset in DATASETS:
        records = read_records(args.workbook, dataset)
        times, time_basis = evaluation_timestamps(records)
        if len(records) <= WARMUP or any(r[1:] != (0,0,0) for r in records[:WARMUP]):
            raise ValueError(f'{dataset}: expected {WARMUP} initial all-zero placeholder rows; '
                             'verify window alignment before excluding records.')
        valid = records[WARMUP:]
        times = times[WARMUP:]
        labels = [int(r[1] == 1) for r in valid]
        candidates = [int(r[2] > 0) for r in valid]
        final = [r[3] for r in valid]
        if any(y > a for a,y in zip(candidates,final)):
            raise ValueError(f'{dataset}: PIAF introduced a new positive alarm')
        print(f'\n{dataset}: {len(records)} records; {len(valid)} valid windows; {time_basis}')
        results = {}
        for stage, alarms in [('before_PIAF', candidates), ('after_PIAF', final)]:
            m, a_rows, e_rows = evaluate(times, labels, alarms)
            results[stage] = m
            summary.append(dict(dataset=dataset, stage=stage, time_basis=time_basis,
                                excluded_initial_rows=WARMUP, **m))
            alarms_all.extend(dict(dataset=dataset, stage=stage, **r) for r in a_rows)
            events_all.extend(dict(dataset=dataset, stage=stage, **r) for r in e_rows)
            def fmt(v): return 'NA' if v is None else f'{v:.6f}'
            print(f'  {stage}: TP={m["TP"]}, FP={m["FP"]}, FN={m["FN"]}, TN={m["TN"]}; '
                  + ', '.join(f'{k}={fmt(m[k])}' for k in ('Precision','Recall','F1','FA_per_h','lead_s','alarm_duration_min'))
                  + f'; ER={m["detected_events"]}/{m["total_events"]}; unmatched={m["unmatched_episodes"]}')
        pre, post = results['before_PIAF'], results['after_PIAF']
        suppressed = [a*(1-y) for a,y in zip(candidates,final)]
        frr = ratio(100*(pre['FP']-post['FP']),pre['FP'])
        piaf_all.append(dict(dataset=dataset, candidate_positive=sum(candidates),
                             retained_positive=sum(final), suppressed=sum(suppressed),
                             suppressed_TP=sum(q*g for q,g in zip(suppressed,labels)),
                             suppressed_FP=sum(q*(1-g) for q,g in zip(suppressed,labels)),
                             FRR_percent=frr))
        print(f'  PIAF: suppressed={sum(suppressed)}, FRR={fmt(frr)}%')
    write_csv(args.out_dir/'metrics.csv', summary)
    write_csv(args.out_dir/'alarm_episodes.csv', alarms_all)
    write_csv(args.out_dir/'event_matches.csv', events_all)
    write_csv(args.out_dir/'piaf_summary.csv', piaf_all)
    print(f'\nResults saved to {args.out_dir.resolve()}')


if __name__ == '__main__':
    main()
