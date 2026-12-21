## Evidence requirements for SDRF annotation and review

### One fact per typed column

- Put each fact in its own typed column. Do not write `comment[protocol]` or any other prose cell: it is not an SDRF term and the maintainers reject it. Reagents go in `comment[reduction reagent]` and `comment[alkylation reagent]`, gels and columns in `comment[fractionation method]`, enrichment or equalization in `characteristics[enrichment process]` or `characteristics[depletion]`, resolving power, isolation width, scan range and collision energy in their own columns.
- Facts without a typed column go into the report: search software and version, renamed files, controller setpoints, conflicts between sources, search rules that differ from the digestion, and how a value was inferred.
- Repeat a column when a run has several values: one `comment[cleavage agent details]` column per enzyme of a combined digest, one `comment[dissociation method]` column per activation type. Give the fragment tolerance that belongs to the recorded activation and analyzer.
- Write values in one form: `30 NCE`, stepped `18 NCE;19 NCE;20 NCE`, `120000 at 200m/z`, `MT=Variable` or `MT=Fixed` on every modification, residues in `TA=` and positions in `PP=`, lower-case labels.
- Take a value the sources establish over `not available`: HCD on an instrument that has no other mode, `normal` when the deposit says disease free, an age range when the paper gives one, the reagents of a named kit. Read the methods, the supplement and the RAW header before leaving a field empty.

### Acquisition and file identity

- Build a table keyed by the exact data filename for every run-level value. Use RAW headers, methods, scan records or a deposited export that names the run. Settings from sampled files hold only for the verified method group. Check every file before writing one constant value. Naming the coverage in the report does not make a value right for the files nobody read.
- Take dates from acquisition timestamps. Filename prefixes, archive dates and search-import dates are other events.
- Read the active scan event with its overrides: stepped energies, isolation, analyzer, first mass, resolving power. Tell configured methods from measured scans.
- Write `comment[chromatography duration]` only as the observed span: last minus first spectrum retention time of that run. A method run time or gradient length is another value. Without the spectra, leave the column out.
- Use the instrument in the RAW header or paper when the PRIDE dropdown disagrees, and report the conflict. A mass analyzer term is not an instrument. For hybrids, verify the installed system, its control software and the analyzer separately.
- Compare the deposit's file list with the SDRF and explain every omitted file. Prove an alias with checksums or identical content.

### Samples, replicates and factors

- Join samples to files through documented identifiers. Equal counts, similar names or a best statistical fit do not establish a mapping. When the main factor rests on an inference, say so first in the report; the file belongs in `sandbox/`.
- Separate subjects, samples, prepared aliquots, fractions and injections. Fractions and repeat injections of one preparation keep one source name.
- Number biological replicates within each factor group, so that two independent samples never share a number. Give a sample with unknown pairing its own number. Record pairing and longitudinal designs in `characteristics[individual]`.
- Groups in a search report can follow injections. Compare their number with the replicate count in the paper and supplement before using them as biological replicates.
- Add a factor for every comparison the study makes, including sampling time, compartment and treatment. Each factor repeats a characteristic or comment column of the same name with identical values. Leave out constant factors and factors that combine others.
- Give standards, pooled QC and library runs a sample type. Use `not applicable` for variables they cannot have, unless the template rejects it, and `not available` for real values the sources do not give. Record disease at collection; a later outcome is a separate variable.
- Compare accessions of one study and use the same tissue label, compartment column, replicate rule, reagents, dissociation term and templates in all of them.

### Search and quantification

- Take tolerances, cleavage and modifications from the deposited search configuration of those runs. Deposited settings win over the paper. Use the paper when the deposit gives nothing and does not contradict it. A software default or an observed mass error is not a configured tolerance.
- Bottom-up: list the modifications the search configured, including protein N-terminal acetylation and isotope labels. Top-down: list one set per sample of known or expected modifications. Never list hits per run.
- Processed targeted runs have search settings: use `not available` when a tolerance is unknown. Record the heavy standards separately from the label of the study sample.
- Confirm run or channel names in the quantitative export before claiming that results exist.

### Validation and review

- Declare SDRF v2.0.0 and every template whose columns the study fills; drop templates that stay empty. Validate with all declared templates in one call.
- Run `sdrf-review-checks <file>`. Fix every finding, or name it in the report with the evidence why the file is right. The reviewer runs it too and reports each unexplained finding as important.
- Write `NT=sdrf-pi;VV=v0.1.0` as the annotation tool for a new file, never `manual curation`. Keep the existing value when correcting a file someone else annotated.
- The reviewer rebuilds the run coverage from the primary evidence and reports an unsupported claim about acquisition, search settings or sample assignment as important, even when validation passes. A run-level value written for files whose header or run-named source nobody read is unsupported, even when the report names the gap; it is not a coverage limitation. It also reports known values that the SDRF leaves out. Keep confirmed findings, open questions and inherited out-of-scope fields apart.
