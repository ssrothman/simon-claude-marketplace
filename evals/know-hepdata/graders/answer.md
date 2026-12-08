---
type: llm
weight: 2
---
PASS if the answer builds the record with hepdata_lib (one table per figure panel or paper table, named after it), reads the values from the analysis outputs rather than digitising, gives asymmetric uncertainties as (minus, plus) with the minus value negative, uses a string independent variable for the categories, checks for NaN or inf values because hepdata-validate accepts them, validates with `hepdata-validate -d <dir>`, and involves the group's HEPData contact or the sandbox upload before the record goes public. FAIL if it skips validation or suggests digitising the figures.
