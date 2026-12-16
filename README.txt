SUPPLEMENTARY EVALUATION MATERIALS
==================================
Manuscript: Self-Supervised Memory-Augmented Anomaly Detection for
Early Stuck-Pipe Warning under Label Scarcity
Manuscript ID: EAAI-26-3734R1

1. PURPOSE AND FILES
--------------------
This package provides an independent metric-level evaluation of the
available E-AMSL prediction sequences for TSPP2 and TSPP3. It supports
verification of individual-run results associated with Tables 7 and 8
and the paired before/after-PIAF evaluation in Table 12 of the revised
manuscript. It follows Sections 4.6.1 and 4.6.2 and the onset-based
association procedure described in the response to Reviewer 3.

Required files:
  E-AMSL_prediction.xlsx  - exported prediction records
  evaluate_metrics.py    - executable independent evaluation script
  README.txt             - this documentation

The workbook audited for this package was E-AMSL_prediction(5).xlsx.
The same workbook may be renamed E-AMSL_prediction.xlsx for submission.
The script does not modify the input workbook. No training code, model
weights, or proprietary network implementation is required to run it.

2. REQUIREMENTS AND EXECUTION
-----------------------------
Python 3.9 or newer and openpyxl are required. Install the dependency:

    python -m pip install openpyxl

Place the files in the same directory and execute from that directory:

    python evaluate_metrics.py E-AMSL_prediction.xlsx

If the original filename is retained, execute:

    python evaluate_metrics.py "E-AMSL_prediction(5).xlsx"

To specify an output directory:

    python evaluate_metrics.py E-AMSL_prediction.xlsx --out-dir results

The script prints metrics and creates CSV files in evaluation_results/
(or the specified output directory):
  metrics.csv        - confusion counts, window-level and event-level metrics
  alarm_episodes.csv - episode boundaries, duration and matching outcomes
  event_matches.csv  - event intervals, earliest matched alarms and lead times
  piaf_summary.csv   - candidate/retained/suppressed counts and FRR

Undefined metrics are reported as NA in the console and blank in CSV.
Full-precision values are saved in CSV; round only for presentation.

3. DATA FORMAT AND EVALUATION INTERVAL
-------------------------------------
Worksheet: Prediction. There are four columns for each test sequence.
The prefix is TSPP2 or TSPP3.

  <prefix> Time            Original exported timestamp (minute resolution)
  <prefix>专家标注         Expert reference annotation
  <prefix> Original_Alarm  Coded candidate/retained alarm record
  <prefix> Prediction      Final binary alarm after PIAF

Reference annotation convention:
  0 = non-event record
  1 = annotated stuck-pipe event
  2 = annotated normal operation interval (non-event for evaluation)

Alarm export convention used for evaluation:
  Original_Alarm = 0: no candidate alarm
  Original_Alarm = 1: candidate alarm retained by PIAF
  Original_Alarm = 2: candidate alarm suppressed by PIAF
  Prediction = 0: final negative decision
  Prediction = 1: final positive decision

The original-alarm interpretation is consistent with the paired fields
in the supplied workbook: all code-1 records have final prediction 1,
and all code-0 and code-2 records have final prediction 0. This is the
export coding convention assumed by the evaluation script; it is not
an independent verification of the upstream PIAF implementation.
The candidate alarm is reconstructed as I(Original_Alarm > 0), and the
binary reference label as I(expert annotation == 1). Actual suppression
is candidate_alarm * (1 - final_prediction).

The model uses a causal window of 125 samples with a sampling interval
of 4 seconds. The first 124 rows of each sequence are initialization
placeholders and are excluded from evaluation. The script checks that
all three label/alarm fields in these rows are zero before exclusion.
Trailing blank cells due to unequal sequence lengths are ignored.
Interior missing records or unexpected codes trigger an error.

                       TSPP2     TSPP3
Original records        8499     12533
Excluded initial rows    124       124
Valid evaluation rows   8375     12409
Positive references      341       346
Negative references     8034     12063

4. TIMESTAMP RECONSTRUCTION
---------------------------
The exported timestamps have minute-level resolution. A continuous
4-second sampling grid is reconstructed separately for each complete
sequence, before excluding initialization rows. The script checks all
possible integer-second starting offsets within the first recorded
minute and retains those reproducing every original minute label.
The earliest compatible offset is selected for reporting boundaries.
For the audited workbook the compatible offsets are 8--11 seconds
(TSPP2) and 32--35 seconds (TSPP3).

These reconstructed timestamps are not original second-resolution
measurements. The compatible offsets differ only by a constant shift
within a sequence and do not affect lead times or elapsed durations.
Consistency with the exported minute labels does not independently
prove that no recording gaps occurred. The reported time-based results
are conditional on the continuous 4-second sampling assumption.
If minute labels cannot be reconciled with the assumed grid, the script
stops rather than silently fabricating a timeline. If second-resolution
timestamps are supplied instead, they are used directly; gaps greater
than 4 seconds or non-increasing timestamps split evaluation segments.
The original exported timestamps remain unchanged in the workbook.

5. METRIC DEFINITIONS
---------------------
Window-level confusion counts use the same binary reference and alarm
sequences as event-level evaluation. Pre-onset positive predictions
with negative reference labels count as FP even if they are matched to
an event at the episode level. No reference relabeling is applied.

  Precision = TP / (TP + FP)
  Recall    = TP / (TP + FN)
  F1        = 2*TP / (2*TP + FP + FN)

Event-level evaluation:
  a. Split the reference and alarm sequences at recording discontinuities.
  b. Extract maximal consecutive positive reference intervals and alarm
     episodes. Negative predictions terminate an episode. No gap merging
     or minimum-duration filtering is applied; a single positive window
     may constitute an episode.
  c. For an event [s_i, e_i] and an alarm episode [a_j, b_j], associate
     the episode if s_i - 300 s <= a_j <= e_i and both are in the same
     continuous recording segment.
  d. Process events chronologically and assign every eligible unassigned
     episode to the current event. An episode can match at most one event.
     An event is detected if at least one episode is assigned to it.
  e. Use the earliest matched episode to calculate lead = s_i - a_j
     in seconds and duration = (b_j - a_j)/60 in minutes. Duration is
     elapsed time between the first and last positive timestamps, not
     the number of positive windows times the sampling interval.
     An episode still active at the end of recording is measured only
     over the available recording. Lead/duration are undefined for
     undetected events. For multiple detected events, the script reports
     their arithmetic mean; here each test sequence contains one event.
  f. ER = detected events / total reference events.
     FA/h = unmatched alarm episodes / normal evaluation hours,
     where normal evaluation hours = (TN + FP)*4/3600.

PIAF contribution:
  The candidate and final alarm sequences are evaluated separately using
  identical labels, timestamps and event-association rules.
  FRR (%) = 100*(FP_before - FP_after)/FP_before.
  With uniform sampling, this measures reduction in cumulative
  false-positive monitoring time. FRR is undefined when FP_before = 0.

6. EXPECTED INDIVIDUAL-RUN RESULTS
----------------------------------
The following results were obtained by executing evaluate_metrics.py
on the audited workbook, not by hard-coding the reported metrics.

Dataset Stage   TP   FP   FN    TN   Precision Recall    F1
TSPP2   Before  341  1340  0   6694  0.202855  1.000000  0.337290
TSPP2   After   341    49  0   7985  0.874359  1.000000  0.932969
TSPP3   Before  346  1306  0  10757  0.209443  1.000000  0.346346
TSPP3   After   346    51  0  12012  0.871537  1.000000  0.931359

Dataset Stage   ER  Unmatched   FA/h      Lead(s)  Duration(min)
TSPP2   Before  1/1     5       0.560119  196      25.933333
TSPP2   After   1/1     0       0.000000  196      25.933333
TSPP3   Before  1/1     6       0.447650  204      26.400000
TSPP3   After   1/1     0       0.000000  204      26.400000

Dataset Candidate Retained Suppressed Suppressed TP/FP   FRR (%)
TSPP2      1681      390      1291        0/1291         96.343284
TSPP3      1652      397      1255        0/1255         96.094946

7. SCOPE AND LIMITATIONS
------------------------
The package contains one exported prediction sequence per test set.
It supports metric-level verification for those records and the paired
PIAF comparison. It does not reproduce the means, standard deviations,
confidence intervals or other statistical aggregates across all ten
training runs, nor the baseline models' results.

The continuous anomaly scores and the corresponding numerical detection
thresholds are not included in the available export. Consequently, the
score-to-alarm thresholding process cannot be independently checked.
Actual alarm suppression can be derived from the supplied records, but
separate pipe-connection and sliding-drilling state masks are not
available. The full PIAF state-classification process is not reproduced.

The two evaluated stuck-pipe incidents do not establish population-level
performance or universal false-alarm-free operation. Zero unmatched
alarm episodes refer only to the supplied evaluation sequences, under
the specified temporal association criterion and sampling assumption.

The materials enable independent recalculation of metrics from existing
predictions, not full reproducibility of the E-AMSL training or inference
pipeline.
