# Changelog

## Version 2.22.7

### Security release

2.22.6 with a newer image, nothing else.

- The image upgrades its Debian packages from the security archive at build time (OpenSSL,
  glibc...; not fatal when the build cannot reach it).

## Version 2.22.6

### Security release

2.22.5 with newer dependencies, nothing else.

- Needs maas-collector 3.14.6 or later (`maas-collector>=3.14.6.dev0`): its paramiko
  moves from 2.8.0 to 3.5 (Terrapin, CVE-2023-48795). paramiko 3 drops the old SSH
  algorithms and DSA keys.
- The image upgrades the setuptools bundled with the python image, which vendored
  jaraco.context 5.3.0 and wheel 0.45.1 (GHSA-58pv-8j8x-9vj2, GHSA-8rrh-rw8j-w5fx).

## Version 2.22.5

### S1 ERRMAT: counted on their RFC datatake

Since 2026-11-26 every S1C / S1D RFC datatake expects one AMH_ERRMAT (DH) or
AMV_ERRMAT (DV). In prod, 329 of the 336 RFC datatakes sensed since 2026-11-27
(counted on 2026-12-04) showed ERRMAT at 0 % in `cds-datatake` while the file was on
every interface (S1C 86766 and 86767 on 2026-12-02), and every one of them was at 0 %
in the per-service completeness (`cds-completeness-s1-*-dd-das`).

- The consolidation read the stored datatake id as hex when the name gives none:
  every decimal string is also valid hex. An ERRMAT, attached to 86766 by the
  completeness, became 550758, then 5572440... and 23105115521328 after its six
  interfaces. Only an id read from the name is converted now.
- The completeness counted the ERRMAT by their stored id, set in memory in the same
  pass and not yet written, so the count found them only by chance (the 7 at 100 %).
  An RFC datatake now finds its ERRMAT by the sensing end, within 600 s of its
  observation, and keeps those whose nearest RFC datatake of the same polarization
  it is.
- The attachment ranked the RFC datatakes by their overlap with the sensing, which
  starts on 2000-01-01: every RFC datatake before the file overlapped it fully. It
  now takes the one nearest to the sensing end (the 218 ERRMAT of 2026-11-21 to
  2026-12-03 end 2 to 6.3 s after the start of theirs).
- The publications of an ERRMAT had no datatake id (`______`) and the per-service
  completeness skipped them. `COMPUTE_COMPLETENESS_V2` attaches them by the same rule.
- Deploy it on the consolidation services (`raw-only-prip`, `-lta`, `-other` for
  AUXIP, `-dd`) and on `completeness-s1` / `completeness-v2-s1`. Until the
  consolidation runs it, each new interface still scrambles the stored id; the
  completeness no longer reads it for an ERRMAT.
- No patch. The datatakes and publications already stored change when computed
  again: replay `update.cds-datatake-s1` for the S1 RFC datatakes and
  `update.cds-publication-s1` for the AMH_ERRMAT / AMV_ERRMAT publications since
  2026-11-26. An ERRMAT product stored with a scrambled id keeps it until a new
  interface reports it: only the completeness of a product attaches it again.

## Version 2.22.4

### ADGS file names: the type of S3 Earth Explorer files, and S2 MPL_TIMELINE

- The S3 parser cut every name at characters 4 to 15, made for the S3 product naming
  (`S3A_SR_2_PMPSAX_...`). The Earth Explorer files ADGS distributes
  (`S3C_OPER_MPL__NPPF__<start>_<stop>_0001.EOF`) came out as `OPER_MPL__N`, `OPER_MPL_DN`
  and `OPER_REP__S`, so the dataflow records `MPL__NPPF_`, `MPL_DNPPF_` and `REP__SUP__`
  never matched them (prod, 90 days to 2026-11-25: S3A, S3B and S3C). A name with `OPER_`
  at character 4 now takes the 10 characters after it, as S1 and S2 do; the `AUX` rule
  still comes first.
- The S2 parser cut `MPL_TIMELINE` (12 characters) to `MPL_TIMELI`. It is now
  `MPL_TIMELINE`, as in the S1 parser and the dataflow (TN-58 table 3.3).
- No patch: documents already stored keep their type until they are consolidated again.

## Version 2.22.3

### Quality disclaimers: the known issue of a revised disclaimer

- maas-cds requires maas-engine 3.3.1. With 3.3.0, the consolidation of a quality
  disclaimer revised in a later month than its first version sent no
  `update.cds-quality-disclaimer`: the update stays in the index of the first month,
  and the engine looked for its bulk result under the new month. So
  `COMPUTE_QUALITY_DISCLAIMER_KNOWN_ISSUE` never ran for it (prod, #422 and #423 on
  2026-11-25). No code change in maas-cds.

## Version 2.22.2

### AIS datatakes: the AI_RAW of the neighbours count

An AI_RAW is attached to one AIS datatake only, the one sharing the most sensing with
it (2.22.0). Its neighbours did not count it: a short AIS datatake inside a long AI_RAW
stayed at 0 %, or without any AI_RAW completeness. In prod, 19 of the 21 S1 AIS
datatakes below 50 % sensed from 2026-11-11 to 2026-11-24 were covered by the AI_RAW of
the datatake next to them (S1C 10308001 at 1.44 %, S1D 5443000 at 20 %, S1C 10426001 at
0 %...).

- The AI_RAW completeness of an AIS datatake also counts the AI_RAW of the same unit and
  timeliness attached to another datatake, clipped to its observation, for the sensing
  its own AI_RAW leave uncovered. A datatake never loses completeness, and the
  neighbours' AI_RAW are neither duplicates nor missing periods of it. The deleted ones
  count as the brothers do: in `original_completeness` only.
- COMPUTE_COMPLETENESS computes the AIS datatakes an AI_RAW covers besides its own
  (`CdsProduct.get_overlapped_compute_keys`).
- A real gap stays: S1C 10447001 (34.6 %) has no AI_RAW from 08:22:36 to 08:27:53 on
  2026-11-22.

### Upgrade

- Deploy 2.22.2 on `completeness-s1`, then run `patch_2_22_2` (`--dry-run` first). It
  computes the AIS datatakes an AI_RAW attached elsewhere overlaps and writes the changed
  ones. In dry run it still computes them and logs the AI_RAW completeness before and
  after. No AI_RAW moves, no datatake is created. It can run again.

## Version 2.22.1

### patch_2_22_0: the AIS datatakes computed

- The 2.22.0 patch stopped on the first AIS datatake to write (`AttributeError:
  'CdsDatatakeS1' object has no attribute 'final_completeness_status'`, a S2 field), after
  recreating the AIS datatakes and attaching the AI_RAW, before computing the datatakes
  and the AI completeness. It logs the S1 `sensing_global_status`.
- It computes all the AIS datatakes again, not only those recreated or that gained or
  lost an AI_RAW in the run, and writes the changed ones: a stopped run leaves no
  datatake behind for the next one. About 0.4 s a datatake, 20,700 AIS datatakes.

### Upgrade

- The engines stay on 2.22.0. Run `patch_2_22_0` from the 2.22.1 image.

## Version 2.22.0

### AIS datatakes and the AI_RAW products

87 % of the `cds-ai-production-completeness` documents had no datatake (`______`), and
about 150 AI_RAW a month were attached to no AIS datatake, mostly on S1D.

- A S1 mission planning report lists its first AIS datatake 2 to 3.5 h after its first
  SAR one, and its consolidation deletes every datatake from its first observation: the
  AIS datatakes of the previous report in between were lost every day. POST_CONSOLIDATE_MP_FILE
  recreated them for S1C only, by a `datatake_id` range compared as strings, which broke
  when the S1C orbit reached 10000. It now recreates them for every S1 unit by time: the
  AIS rows of the previous report from the first observation of the report to its first
  AIS one (to the next report when consolidated again), unless a datatake with their id
  exists. A report without AIS (S1A) recreates nothing.
- An AI_RAW goes to the AIS datatake overlapping its sensing widened by 10 min
  (`MATCHING_DELTA_PRODUCTS`) with the timeliness of its packet store when the PRIP gives
  it (S1C), the one sharing the most sensing with it, else the closest. It used to need
  one datatake covering its whole sensing: an AI_RAW over two datatakes had none. An
  AI_RAW moving to another datatake has the one it leaves computed again.
- COMPUTE_AI_RELATED runs beside COMPUTE_COMPLETENESS and copied the datatake of the
  AI_RAW before it was attached: it now looks the datatake up itself.

### Upgrade

- Deploy 2.22.0 on `raw-only-mp`, `completeness-s1` and `completeness-common`, then run
  `patch_2_22_0` (`--dry-run` first): an older post-consolidation keeps deleting the S1D
  AIS datatakes.
- The patch recreates the AIS datatakes each report deleted, from the first datatake of
  the unit (the S1D mission planning before is a test one), attaches every AI_RAW again,
  computes the datatakes recreated or that gained or lost an AI_RAW, then gives the AI
  completeness the datatake and timeliness of its AI_RAW (from 2.22.1, all the AIS
  datatakes are computed). Dry run on prod (2026-11-06):
  685 AIS datatakes (S1C 181, S1D 504), 2,643 AI_RAW attached, 145 moved, 77 without any
  AIS datatake planned, 1,631 datatakes to compute, 24,678 of 28,331 AI completeness.
- In dry run nothing is written: the AI_RAW are attached to the datatakes it would
  recreate, the datatakes are only counted.
- The patch can run again: what is in line already is skipped.

## Version 2.21.3

### Completeness V2: the live pass only

2.21.2 computed the S1 / S2 completeness V2 twice, as the datatakes, to keep the
completeness with the deleted publications in `original_completeness`. The
per-service completeness does not need it: COMPUTE_COMPLETENESS_V2 makes the live pass
only, as 2.14 did, and writes neither `original_completeness` nor `duplicateds`. A
publication deleted from its service still does not count.

### Upgrade

- Deploy 2.21.3 on `completeness-v2-s1` and `completeness-v2-s2` instead of 2.21.2.

## Version 2.21.2

### Completeness V2 for S1 and S2

From 2.15.0, COMPUTE_COMPLETENESS_V2 failed on every S1 and S2 message (`TypeError:
CdsCompleteness.find_brother_products_scan() got an unexpected keyword argument
'include_deleted'`): the S1 / S2 compute it shares with the datatakes asks for the
deleted documents too and reads their deletion trace, which the publications did not
have. `completeness-v2-s1` / `-s2` stayed on the 2.14.18 / 2.14.25 images.

- `CdsCompleteness.find_brother_products_scan` takes `include_deleted`, like the
  datatake one: a publication deleted from its service (`deletion_issue` or
  `deletion_date`, set by TRACK_DELETION) counts in `original_completeness` only, no
  longer in the live completeness as on 2.14. Both passes share one query per product
  type.
- `CdsPublication.deletion_trace()` / `deletion_trace_by_interface()`: the deletion is
  reported on the interface of the publication's own service.
- No `duplicateds` on the per-service completeness, which does not look for duplicated
  publications.

### Upgrade

- Deploy 2.21.2 on `completeness-v2-s1` and `completeness-v2-s2`; the other engines can
  stay on their version. The completeness documents gain `original_completeness` as
  they are computed again, dynamically mapped in `cds-completeness-*`.

## Version 2.21.1

### patch_2_21_0 on the whole period

The 2.21.0 patch stopped in production after its datastrips and 1,529 granules and
tiles (`ScanError: Scroll request has only succeeded on 1 (+0 skipped) shards out of
3`): a page of 1,000 datatakes, re-attached one by one, outlived the 5 min scroll of
the scan. The dry runs, on fewer than 1,000 datatakes, never fetched a second page.

- The scans of the patch keep their scroll 1 h, and the datatakes come by pages of 100.
- All the S2C datatakes of the period are computed again, not only the ones that gained
  or lost a product in the run: the products a stopped run re-attached were on their
  datatake for the next run, which left 34 datatakes uncomputed. Only the changed ones
  are written.
- A failed action, such as a version conflict with an engine writing the same document,
  is logged and the patch goes on.
- The OpenSearch request log stays at WARNING with `-v`.

### Upgrade

- Run `patch_2_21_0` from the 2.21.1 image; the engines stay on 2.21.0. It can run on
  the period of a stopped 2.21.0 patch.

## Version 2.21.0

### S2C datatakes and the mission planning shift

The S2C mission planning is about 30 s late on the real sensing. Datastrips were
attached to the previous datatake, and the granules of their product group stayed
without datatake: datatakes reported incomplete while every product had arrived
(S2C-11224-4 / 11224-5, 10423-x, 11177..11225-x).

- The S2C datatakes are compared to the sensing shifted by 30 s (`S2C_MP_SHIFT_SECONDS`)
  wherever a document is attached by its sensing: the consolidation of products and
  publications (`find_nearest_datatake`, which also fetches the datatake starting up to
  30 s later) and the datastrips in COMPUTE_COMPLETENESS.
- COMPUTE_COMPLETENESS checks the datatake of an attached datastrip again: it moves when
  its datatake no longer covers its shifted sensing and another one does. The datatake it
  leaves is computed again.
- A S2C product group held by no datatake yet gives its datatake from the group date
  shifted by 30 s, so the L0 granules arriving with their datastrip are attached at once.
  When two datatakes hold the group, the one covering the group date wins.
- A S2 datatake owns the product groups of its L0 datastrips (of the other levels when
  it has none): `product_group_ids` drops the groups of datastrips that moved, and
  holds only the groups of datastrips. The datatake takes the products of all its
  groups, not only of the first one, but never their datastrips, which follow their
  sensing.

### Upgrade

- Deploy 2.21.0 on `completeness-s2` and on the `raw-only-*` engines consolidating S2
  products and publications, then run `patch_2_21_0` (`--dry-run` first): an older
  engine keeps attaching new S2C documents without the shift.
- The patch brings the S2C documents sensed since `PATCH_2_21_0_FROM` (environment,
  default `2026-09-01T00:00:00.000Z`) in line: it moves the datastrips, attaches the
  granules and tiles to the datatake owning their group, computes again the datatakes
  that gained or lost a product, then moves the publications to the nearest datatake of
  their shifted sensing.
- The per service S2 completeness (`cds-completeness-s2-*`) is not computed: from 2.15
  its S2 compute fails (`CdsCompleteness.find_brother_products_scan` has no
  `include_deleted`). The patch logs the datatakes whose publications moved, per index;
  replay them to the 2.14 completeness-v2-s2 on `update.cds-completeness-s2`.
- In dry run, the patch writes nothing: the granules it attaches and the datatakes it
  computes are counted from the datastrips as they are, before their move.
- The patch can run again: what is in line already is skipped.

## Version 2.20.0

### Engine configuration in OpenSearch

- Requires maas-engine 3.3.0 (maas-model 3.2.0): the engines can load their configuration
  from the `maas-engine-config` index (`CONFIG_BACKEND=opensearch`, `CONFIG_SERVICE`) and
  write their entry of `maas-engine-catalogue`. `file` stays the default.
- A `QUERY_ENGINE` service must declare `collect-exchange` in its `amqp` list to replay raw
  data, and set `output_routing_key` whenever it sets `output_document_class`.
- Rollout: the engines run this release before any producer sends `output_document_class`.

## Version 2.19.0

### Absolute orbit in the AI completeness

- The `cds-ai-production-completeness` documents gain `absolute_orbit` (keyword), read
  from the AI_RAW product name: `007290` in
  `S1C_AI_RAW__0____20260419T201846_20260419T203117_007290________2DFD.SAFE` gives
  `7290`, without the leading zeros, like the datatake and HKTM orbits. The AI_RAW name
  carries no datatake id, so `datatake_id` stays empty whenever no AIS datatake matches
  the sensing; it is still filled when one does.
- A document created from the AISAUX alone has no `absolute_orbit` until its AI_RAW
  arrives.
- `extract_absolute_orbit_from_hktm_product_name_s1` is renamed
  `extract_absolute_orbit_from_product_name_s1`, as it now serves both product types.

### Archive indices

- The `raw-data-backup` template (alias `raw-data-backup`, pattern `raw-data-backup-*`, one
  index per year) holds the reports of the archive and of the collectors' backups. Besides
  the report fields of maas-collector, it maps `origin` (`collector` or `archive`),
  `backup_name`, `operation_id`, `product_id`, `product_name`, `written_md5` and
  `catalogue_checksum` as keywords, and `status` is `OK`, `KO`, `REPLACED`, `SKIPPED` or
  `REQUESTED`.
- The `raw-data-dm-cdse-product` template (pattern `raw-data-dm-cdse-product-*`) holds the
  CDSE products the `cdse` collector indexes: identifier, name, size, dates and
  `origin_checksum_md5`, the checksum the archive compares with the object it wrote.
- The classes `Backup` and `DmCdseProduct` are generated from them. The `fastapigen`
  `api` key of the download manager's copies is dropped.

### Upgrade

- Run `patch_2_19_0` (`--dry-run` first) before starting the engines. It puts the
  `cds-ai-production-completeness` template and adds `absolute_orbit` to the mapping of
  the existing index, alone: it is a single index, and a field written before that is
  mapped dynamically as `text`. An index that mapped it otherwise, the engines having
  run first, is reindexed with the template. The patch then fills `absolute_orbit` on
  the existing documents from their AI_RAW name (`input_name`); those without one, an
  AISAUX alone, get it when their AI_RAW arrives.
- The patch can run again: an index that maps the field already only gets it put
  again, and only the documents without `absolute_orbit` are updated.
- Install the two archive templates with
  `maas_engine.update.migration -i raw-data-backup raw-data-dm-cdse-product` before the
  first archive report. Check first that no `raw-data-backup-*` index exists: a first
  report would create it with dynamic mappings, which are kept for good.

## Version 2.18.1

### AIS datatakes in the anomaly correlation

- The datatake ids of the impacted observations of an anomaly (GSANOM) are no longer
  skipped when they come from an AIS format: the S1 datatake ids may now have up to 7
  digits (`S1D-5189000`) instead of 6.

## Version 2.18.0

Requires maas-engine 3.2.0: QUERY_ENGINE re-emits query results under another class and on the raw exchange (ocs-operator replays).

### S3 missing orbits and the S3C commissioning numbering

- A S3 cycle no longer has a fixed number of orbits (385 until now). Across cycles, the
  missing orbit detection lists only the orbits of the latest cycle, from `<cycle>-001`:
  between `S3B-068-380` and `S3B-069-003` only `S3B-069-001` and `S3B-069-002` are
  missing, the end of cycle 068 is unknown.
- No missing orbit is generated when the numbering goes backwards while the time goes
  forward, or when more S3 orbits are missing than the elapsed time can hold (101
  minutes per orbit). This applies to COMPUTE_S3_COMPLETENESS and to
  COMPUTE_MISSING_COMPLETENESS_SPLITTED; the S5 datatakes skip the time check.
- COMPUTE_MISSING_COMPLETENESS_SPLITTED dated the generated orbits in the reverse order:
  the oldest missing orbit got the most recent estimated dates. They now go back in time
  from the current orbit.
- During the S3C commissioning, the numbering went `003-110 → 004-001 … 009-189 → 003-111`,
  and the nominal numbering reuses those identifiers later. A S3 datatake_id that is not
  the orbit expected at the product sensing time gets the `-COM` suffix
  (`S3C-004-001-COM`): its completeness documents never mix with the nominal orbits, and
  it is kept out of the missing orbit detection. The expected orbit is counted from the
  reference of the satellite, a nominal datatake and its sensing start, at 385 orbits per
  27 days, give or take 2 orbits. The references are `ORBIT_REFERENCES` in
  `S3DatatakeIdStrategy` (`maas_cds/lib/orbit_id_strategy.py`); a satellite without one
  is never tagged.

### Upgrade

Run `patch_2_18_0` (`--dry-run` first) before the S3C nominal numbering reaches
`004-001` again. For each satellite with a reference, it tags the abnormal products and
publications, moves their `cds-s3-completeness` and splitted completeness documents under
the tagged key, and deletes the completeness documents generated as missing from the
broken numbering: those not matching their observation time, without products. It scans
every untagged product and publication of those satellites. S3C is the only satellite with
a reference (`S3C-003-121`, 2026-10-26T08:32:12Z); its numbering was broken from 2026-09-21
to 2026-10-20.

Replaying the S3C products of that period re-tags them and builds the tagged completeness,
but deletes nothing: run the patch anyway, after the replay, to remove the untagged
leftovers.

## Version 2.17.0

### Deletion tickets follow their attachments

- CONSOLIDATE_DELETION can now keep the deletions of a ticket in line with the files
  attached to it. When an attachment is replaced by a newer file for the same service,
  uploaded again with products removed, or detached from a ticket that keeps another
  attachment, the products and publications that only it listed are no longer flagged
  deleted, and its rows in `cds-interface-product-deletion` are deleted.
- The rollback only clears what the ticket set. On a product, it removes the
  `<interface>_<service>_is_deleted`, `_deletion_issue`, `_deletion_date` and
  `_deletion_cause` fields that carry the ticket key, then recounts `nb_dd_deleted` or
  `nb_lta_deleted`. On a publication, it removes `deletion_issue`, `deletion_date` and
  `deletion_cause`.
- An attachment is identified by its JIRA identifier, which changes at every upload,
  even when the file does not. maas-collector 3.10.0 and later stamp it on each row as
  `attachment_id` and `attachment_created` when the JIRA collector configuration of the
  deletion tickets sets `"attachment_extra_fields": {"attachment_id": "id",
  "attachment_created": "created"}` and `"attachment_date_fields":
  ["attachment_created"]`. The ticket gives its current attachments in `attachment_ids`
  and `attachments`: add ``"attachment_ids": "`this`.fields.attachment[:].id"`` and
  ``"attachments": "`this`.fields.attachment[:].filename"`` to its extractor, which
  must keep `"allow_partial": true`, as the deployed ones do: otherwise a ticket
  without attachments fails its extraction. A ticket with one attachment gets them as
  a single value, which reads as a list of one.
- Until that configuration changes, nothing changes: a row without `attachment_id` is
  never rolled back, and a ticket without `attachment_ids` never has a detached
  attachment. Do not change it yet, see "Do not turn on yet" below.
- An attachment belongs to the service its file name names: `werum`, `exprivia`,
  `acri`, `cloudferro`, `dlr`, `cdse`, `dhus`, or the service name itself (new option
  `interface_dict`). When the name names none, it belongs to the only deletion interface
  of the ticket. Within a service, the most recent attachment wins.
- When all the rows of a ticket come from attachments it no longer lists, for example
  while the rows of a new upload are not collected yet, the whole ticket is rolled back,
  with the warning `every attachment is superseded or detached: rolling back the whole
  ticket`. Removing every attachment from the ticket rolls nothing back, see "Do not
  turn on yet" below.
- Tickets of more than 10000 rows or products are handled in full. Before, only the
  first 10000 rows, products and publications were read.
- When its `send_reports` option is true, CONSOLIDATE_DELETION now reports the products
  and publications it marks or clears on the mission routing keys
  (`update.cds-product-s2`, `update.cds-publication-s2`, ...), which recomputes their
  completeness. 2.16 never sent these reports. The option defaults to false.
- The `raw-data-product-deletion` and `cds-interface-product-deletion` templates gain
  `attachment_id` (keyword) and `attachment_created` (date). The
  `raw-data-deletion-issue` and `cds-deletion-issue` templates gain `attachments` and
  `attachment_ids` (keyword). `cds-interface-product-deletion` also maps
  `ingestionTime`.

### How CONSOLIDATE_DELETION processes a message

- A ticket is handled chunk by chunk: the engine looks up the products and publications
  of `terms_chunk_size` names (1024 by default), hands their changes to the bulk, which
  writes them 500 at a time, then moves on to the next names. A big ticket only takes
  longer.
- A `CdsInterfaceProductDeletion` message looks up only the names it carries, unless an
  attachment of the ticket is superseded: the rollback then needs the whole ticket. A
  `CdsDeletionIssue` message still looks up every name of its tickets.
- A `CdsInterfaceProductDeletion` message reads the other rows of its tickets only when
  an attachment identity is recorded, on the ticket (`attachment_ids`) or on one of its
  rows (`attachment_id`), which one count per ticket tells. Then it reads every row of
  the ticket, 4 fields each: a ticket of N rows, sent 128 rows per message, reads about
  N²/128 rows over its first ingestion. Until the collector configuration changes, it
  reads none.
- `max_documents` (50000 by default) limits the documents matched by one chunk. Above
  it, the match is pathological: the message is rejected and logged as
  `NORMAL_REJECTION` instead of being requeued, and the later tickets of the message are
  dropped with it. The changes already sent stay written, but those still waiting for
  a bulk request, up to 500, are dropped with the message, and the rows of a superseded
  attachment are kept.
- `max_documents` also limits the documents written for every ticket of a message but
  the last, whose identifiers the engine keeps until the end of the run. Above it, the
  rest of the message is left to its retry: the engine requeues it once the bulk is
  over, and the retry finds the documents already written unchanged. A message that
  writes W such documents takes about W / `max_documents` + 1 runs.
- When several tickets of a message list a product, the last one marks it: the deletion
  issue, date and cause of a service on the product, and of the publication on that
  service, are the ones of that ticket. The tickets come in payload order in a
  `CdsDeletionIssue` message, in ticket key order in a `CdsInterfaceProductDeletion`
  message. A ticket that only rolls the product back does not count. A ticket listed
  twice in a message is applied once.
- A product or publication changed by several tickets of a message, on different
  services or by a rollback, is written once per run: the message is requeued to
  finish it, once per further ticket that changes it.
- The rows of a superseded attachment are deleted in a bulk of their own, once a run
  has written every change of the message with no error and left nothing to a retry. A
  run that ends in a requeue keeps them, so that its retry reconciles the same tickets
  and redoes a rollback or a mark that failed.
- With `send_reports` enabled, the products and publications written by a run that
  ends in a requeue are not reported: the consumer only sends the reports of a message
  it acknowledges, and the retry finds them unchanged.

### S3P session completeness

- CONSOLIDATE_S3P_SESSION computes the sensing completeness of each session from the
  validity of its L0PP granules. The new `completeness` list has one entry per level-0
  product type of `ocs-config-completeness-s3`, plus `OL_0_CR____` (44 minutes), with
  `product_type`, `value`, `expected`, `value_adjusted`, `percentage`, `status`,
  `sensing_start_date` and `sensing_stop_date`.
- A product type the session misses reads 0%. It is dated at the middle of the sensing
  the session covers, or of its acquisition window, so that it shows on the time axis.
- A granule type counts as its full orbit type: `TM_0_NAT__G` as `TM_0_NAT___`. When
  the configuration has several timeliness for a product type, the `NR` record gives the
  expected sensing.
- The session also gets a completeness over all its product types: `global_value`,
  `global_expected`, `global_value_adjusted`, `global_percentage` and `global_status`.
- Each L0PP granule added from now on records its `timeliness`, read from its name.
- The engine loads `ocs-config-completeness-s3` once per process: restart it after a
  change. Without that index, it logs `No S3 completeness configuration: the session
  completeness will not be computed`, and the sessions only get the `OL_0_CR____` entry.

### S3P missing downlink orbits

- When CONSOLIDATE_S3P_SESSION consolidates a session that holds a `TM_0_HKM__G`
  granule, it looks for the previous session of the satellite, by downlink orbit. For
  each downlink orbit in between, it creates a session
  `<satellite>_MISSING_______<orbit>`, with `is_missing: true` and every expected
  product type at 0%.
- Their acquisition times are spread over the time between the two sessions, or one
  nominal 101-minute orbit apart when the previous session has no date. When the new
  session itself has no date, they are created undated, with the warning `No date to
  place the <count> missing session(s) on the time axis`. Only the 100 most recent
  missing orbits of a gap are created, with a warning.
- When a session arrives for an orbit that has a missing session, the missing session
  is deleted.
- Real sessions have no `is_missing` field: leave the missing ones out with
  `NOT is_missing:true`, not with `is_missing:false`.
- The `s3p-session` template gains `is_missing` (boolean), `l0pp_granules.timeliness`,
  the `completeness` object and the `global_*` fields.

### Other changes

- The S3 and S5 completeness share one implementation of the orbit arithmetic that
  finds the missing datatakes. It finds the same datatakes as before.

### Documentation

- New page "Product type update": how to add or change a product type in the dataflow
  configuration, and bring the existing products and publications in line.

### Do not turn on yet

- **Attachment reconciliation.** Keep the deletion ticket collector configuration as it
  is: four known problems are fixed in a later release.
  - Attachments are grouped by service only. Two lists of one service on one ticket,
    for example one per satellite, do not add up: the older one is rolled back and its
    rows are deleted.
  - Rolling a product back for one ticket clears the mark of that service even when
    another ticket still lists the product and its mark was overwritten by the first.
  - Removing the last attachment of a ticket rolls nothing back: the ticket then has no
    `attachment_ids`, which reads as a ticket collected before attachment identities,
    and its products and publications stay flagged deleted.
  - A new upload is taken as current from its first rows: the first message of its rows
    rolls back every product of the ticket whose new row is not tracked yet, and the
    next messages mark them again, a message at a time.
- **CONSOLIDATE_S3P_SESSION on 2.17.** A missing session is deleted from `s3p-session`
  when its real session arrives, but an export of `s3p-session` to another store keeps
  it. Make such an export drop the missing sessions an orbit's real session replaces
  before the S3P engine runs 2.17.

### Upgrade

- From 2.15 or older, do the 2.16.0 upgrade first, `patch_2_16_0` included: the S3P
  engine reads `ocs-config-completeness-s3`.
- 2.17.0 has no patch command, and the engines never put templates. Before you start
  the 2.17 engines, put the five changed templates (`cds-deletion-issue`,
  `cds-interface-product-deletion`, `raw-data-deletion-issue`,
  `raw-data-product-deletion` and `s3p-session`) and add their new fields to the
  mapping of the existing indices (`PUT <index>/_mapping`): a template only applies to
  the indices created after it. A field written before that is mapped dynamically,
  `global_status` and the other keywords as `text` and `global_value` as `long` or
  `float`, depending on the first session written, and only a reindex changes it.
  `s3p-session` is a single index. Read the mapping of an index first (`GET
  <index>/_mapping`) and leave out of the `PUT` the fields it already maps:
  `ingestionTime` in particular, already mapped as a `date` when it was written, is
  rejected with a different `format`.
- Existing sessions get their completeness when they are next consolidated. Missing
  orbits are only looked for from the sessions consolidated after the upgrade, back to
  the previous session of the satellite.

### Known issue

- COMPUTE_COMPLETENESS_V2 still rejects the S1 and S2 messages with
  `CdsCompleteness.find_brother_products_scan() got an unexpected keyword argument
  'include_deleted'`, as in 2.15 and 2.16.

## Version 2.16.0

### OCS configurations move to `ocs-config-*`

- The configurations that only OCS uses move to `ocs-config-*` indices:
  `maas-config-dataflow`, `maas-config-completeness`, `maas-config-completeness-s3`,
  `maas-config-completeness-s5`, `maas-config-mission`, `maas-config-satellite` and
  `maas-config-service` become `ocs-config-dataflow`, `ocs-config-completeness`,
  `ocs-config-completeness-s3`, `ocs-config-completeness-s5`, `ocs-config-mission`,
  `ocs-config-satellite` and `ocs-config-service`. `maas-config-*` keeps what the MAAS
  framework itself configures, such as the collectors in `maas-config-collector`.
- The 2.16 engines read the dataflow and completeness configurations from
  `ocs-config-*` only. Engines still on 2.15 keep reading `maas-config-*`.
- The templates are renamed after the new indices (`ocs-config-*_template.json`), and
  the configuration classes become `OcsConfigDataflow`, `OcsConfigCompleteness`,
  `OcsConfigCompletenessS3`, `OcsConfigCompletenessS5`, `OcsConfigMission`,
  `OcsConfigSatellite` and `OcsConfigService`. Code that imports `MaasConfigDataflow`
  and the other old names, or asks `MaasConfigManager` for them, must use the new ones.
- The mission, satellite and service templates gain the `valid_from` and `valid_to`
  dates, which ocs-operator-backend fills.

### Migration `patch_2_16_0`

- New command `patch_2_16_0`, with the options of the other patches: `-d` /
  `--dry-run`, `-r` / `--resources` (`/app/resources` by default, as in the image) and
  the OpenSearch connection settings.
- For each of the seven configurations, it puts the `ocs-config-*` template, creates
  the index if needed, then copies the documents of the old `maas-config-*` index into
  it, with their ids. It never overwrites a document already in the new index, so it
  can run again: it logs `<index>: N documents copied, M there already`. A missing old
  index is skipped.
- It also puts the new `maas-config-collector` template. When the
  `maas-config-collector` index does not map `interface_name` as a keyword yet, the
  patch reindexes it with this template: the index is copied to
  `migrating-maas-config-collector`, deleted and filled again, ids kept. Do not write
  to it while the patch runs.
- It neither changes nor deletes the seven old indices, nor their templates. It ends
  with a warning that lists the old indices, to delete by hand once the engines run on
  `ocs-config-*`.
- With `--dry-run`, it logs the templates it would put and the copies it would make,
  and writes nothing. It does not check whether `maas-config-collector` needs the
  reindex.

### TRACK_DELETION and the collector configurations

- TRACK_DELETION finds the collector configuration of an interface by the
  `interface_name` field of the `maas-config-collector` documents, instead of using the
  interface name as the document id: the configuration API gives the documents it
  creates counter ids. It also finds them in an index not remapped yet, through
  `interface_name.keyword`.
- When several documents have the same `interface_name`, TRACK_DELETION uses none of
  them. It logs `Several collector configs for <interface>: none is used` and, as when
  there is no configuration, does not check the products of that interface.
- The `maas-config-collector` template maps `interface_name` as a `keyword` and marks
  the index free-form (`_meta.free_form`), for the configuration API that maas-model
  generates.

### Connections from OpenBao / HashiCorp Vault

- `el_grando_satruman` can read its OpenSearch and AMQP connections from OpenBao or
  HashiCorp Vault, like the engines. Set `ES_VAULT_PATH` and `AMQP_VAULT_PATH`
  (`--es-vault-path`, `--amqp-vault-path`) to the secrets that hold each connection's
  `url`, `username` and `password`, and the vault settings, each with a matching
  `--vault-*` option: `VAULT_ADDR`, `VAULT_KV_MOUNT`, `VAULT_AUTH_METHOD`, then
  `VAULT_ROLE_ID` and `VAULT_SECRET_ID_FILE` for AppRole, or `VAULT_TOKEN_FILE` (else
  `VAULT_TOKEN`) for a token. Without this fix, once maas-engine 3.1.0 was installed,
  a vault path made it stop with an `AttributeError` on `vault_addr`.
- The engines and the `patch_*` migrations, `patch_2_16_0` included, take the same
  settings through maas-engine 3.1.0. The migrations only open the OpenSearch
  connection. maas-engine's `docs/vault.md` describes the secrets, the deployment
  behind a proxy and the errors at startup.

### Fixes

- The expected tiles of a Sentinel-2 product whose footprint crosses the antimeridian
  (longitude ±180°) are now searched with the footprint cut there, into parts that
  stay within [-180, 180]. The old correction dropped the points within 0.01° of
  ±180°, which could leave an unclosed ring that OpenSearch rejected. The search then
  fell back on the original footprint, which across the antimeridian matched a band
  around the globe and thousands of tiles. When OpenSearch rejects a cut footprint, the
  search now uses the bounding box of each part: a few tiles too many, but only around
  the footprint.

### Requirements

- maas-cds now requires maas-engine 3.1.0 or a later 3.x (was `>=3.0.1`) and
  maas-collector 3.11.0 or a later 3.x (was unpinned), their OpenBao / Vault releases.
  Both bring maas-model 3.1.0 or later with its `vault` extra, which installs `hvac`.
- The requirements read `maas-engine>=3.1.0.dev0,<4` and
  `maas-collector>=3.11.0.dev0,<4`. The `.dev0` lets pip also install their
  development builds made after those releases, like 3.1.0.post1.devN, from the Nexus
  dev index, which holds no releases.

### Upgrade

- Run `patch_2_16_0` before starting any 2.16 engine, first with `--dry-run`, then for
  real. The 2.16 engines read their dataflow and completeness configurations from the
  `ocs-config-*` indices that the patch creates and fills.
- From the patch until every engine runs 2.16, do not edit the seven old
  `maas-config-*` indices. The patch never overwrites a document it already copied, so
  running it again would not carry the edit over: the 2.16 engines would never see it,
  and it would be lost with the old index.
- Before TRACK_DELETION runs on 2.16, check that each interface has a single
  `maas-config-collector` document: when it has several, none is used.
- A snapshot policy that selects `maas-*` does not cover the new `ocs-config-*`
  indices. Add them to a snapshot policy, and check that a snapshot holds them, before
  you delete the old indices.
- Once every engine runs 2.16 and nothing else reads them, delete the seven old indices
  by hand. Their `template_maas-config-<kind>` templates can go with them. Keep
  `maas-config-collector` and its template, which stay in use.

Earlier versions are only recorded in the git history.
