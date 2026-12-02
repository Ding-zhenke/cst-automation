# Compare two saved candidates

Run the [offline comparison](../scripts/compare_candidates.py) on the baseline and proposed candidate before explaining frequency shifts or preparing a geometry preview. Add a comparison section to each project-owned workflow. Give equivalent measurements the same field name on both sides. Use relative paths from the workflow file and the actual simulator working directory for relative SNP references.

Example fragment for an ADS netlist and a CST parameter readback:

    "comparison": {
      "netlist": "hb/submitted.ckt",
      "fields": {
        "pitch": {"kind":"parameter","name":"Pitch","unit":"um"},
        "bias source": {"kind":"instance","name":"BiasSource"},
        "RF drive": {"kind":"instance","name":"RfSource"},
        "end filter": {"kind":"instance","scope":"EndCell","name":"EndFilter","allow_absent":true},
        "EM block": {"kind":"network","scope":"EndCell","name":"EM"},
        "reference planes": {"kind":"json","path":"ports.json","pointer":"/reference_planes"}
      }
    }

For the other candidate, pitch can use a native readback selector such as

    {"kind":"json","path":"Model_Parameters.json","pointer":"/parameters","key":"name","row":"Pitch","column":"value","unit":"um"}

or a unique row in an exported table, e.g.

    {"kind":"csv","path":"geometry.csv","key":"parameter","row":"pitch","column":"value","unit":"um"}

Select revision or run, relevant source and pump definitions, pitch and thickness, reference plane, terminations, retained/removed branches, and where the EM network starts and ends, as appropriate to the comparison. Inspect actual source instances with their driving parameters. Saved default variables can also exist in a static testbench. An instance selector reads one unconditional local definition in a cell reachable from the top design. Check the parent cell's instance too when distinguishing mirrored or repeated occurrences. Units for bare values come from the supplied readback convention. Parameter selectors read standalone literal assignments at the top level or inside a named cell. For ADS parameters declarations and parent instance overrides, select the parent instance and compare its evaluated parameter readback. Expressions require evaluated readback to compare physical values.

Run from the installed skill directory:

    python scripts/compare_candidates.py baseline/workflow.json candidate/workflow.json
    python scripts/compare_candidates.py baseline/workflow.json candidate/workflow.json --format markdown

JSON records source paths and SHA-256. Markdown shows changed, same and unresolved values and draws the ordered pins from those same records. The preview describes selected connections at netlist cell scope. Compare declared physical reference planes from the native port records. A network selector resolves and hashes the actual SNP and reads the port count from its filename; it does not establish geometric coverage by itself. Set comparison.netlist_cwd when the run resolved relative File paths from a separate folder. Exit 0 reports a resolved comparison including any differences, 1 lists unresolved evidence, and 2 reports invalid input.
