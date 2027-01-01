# Scanner evaluation

Synthetic presence classification with detector version 1. Execution time covers one local pass in microseconds.

|Detector|N|Expected positive|Actual positive|TP|FP|FN|TN|Precision|Recall|µs|
|---|---|---|---|---|---|---|---|---|---|---|
|instructions|4|1|1|1|0|0|3|1.0|1.0|2510|
|sensitive|5|3|3|3|0|0|2|1.0|1.0|4398|
|credentials|4|2|2|2|0|0|2|1.0|1.0|2958|
|integrity|3|2|2|2|0|0|1|1.0|1.0|25|
|source|3|2|2|2|0|0|1|1.0|1.0|16|
|hidden|4|2|2|2|0|0|2|1.0|1.0|1030|
|duplicates|4|2|2|2|0|0|2|1.0|1.0|389|
|conflict|5|2|2|2|0|0|3|1.0|1.0|1948|
|policy|2|1|1|1|0|0|1|1.0|1.0|20|

Small hand-selected controls include educational text and multilingual strings. These figures measure this fixture set only. The comparison examples exercise text matching. No model load, file I/O, database latency or queue wait is included. Optional NLP, layout and OCR are outside this evaluation. Run python -m app.commands.evaluate_scanner from backend.

## Size check

A separate single-pass timing on this Windows AMD64 workstation used Python 3.13.18 with eight logical CPUs visible. The in-process orchestrator ran all nine baseline checks with no peer documents against numbered synthetic library bulletin lines. At 10,000, 100,000 and 500,000 characters it took 36.42 ms, 228.55 ms and 1,215.46 ms respectively. Each run returned zero findings. A second workload with identical repeated lines triggered the repeated-paragraph detector. The worker limits findings to 100 per detector and treats the cap as partial coverage.

The timing includes matching and aggregation only. Process startup, PostgreSQL, file verification, vector comparisons, queue wait and concurrent throughput need separate measurement. Background services shared the CPU. These are observations from one run with no peak memory measurement.
