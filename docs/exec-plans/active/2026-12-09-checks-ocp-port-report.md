# checks-ocp-port report
Branch: gpt/checks-ocp-port   Base: ffb0be0de4b12b188155f55f3b8218c2efcb066d   Head: 7a7e087
## Result
DONE -- OCP geometry analysis, healing, splitting and graph extraction work without the shim fixture; pythonocc runtime verification remains for its machine.
## Commits
- 7c0e0f1 route geometry analysis through compatibility layer -- verified by `/home/sumanth/.venvs/simready-ocp/bin/python -m pytest -q -p no:cacheprovider --ignore=tests/test_defect_head.py` -> 489 passed, 30 skipped, 6 deselected, 4 warnings in 119.51s.
- 7a7e087 preserve pythonocc backend when optional iterator/topology helpers are absent -- same full-suite command -> 489 passed, 30 skipped, 6 deselected, 4 warnings in 120.57s; compatibility tests -> 30 passed, 1 skipped.
## Checks
- a-suite-green: PASS -- latest full command above: 489 passed, 30 skipped, 6 deselected; zero failures in 120.57s.
- b-no-occ-core: PASS -- prescribed grep pipeline produced no output; positive control found four OCC.Core references in occ_compat.py.
- c-no-shim-fixture: PASS -- `grep -rn shim_check_names tests/` produced no output; `git show ffb0be0:tests/conftest.py | grep -n shim_check_names` found line 24.
- d-heal-runs: PASS -- prescribed analyze_file smoke_box command -> heal_attempted=True.
- e-multibody-split: PASS -- prescribed analyze_file multi_body command -> bodies=2.
- f-pythonocc-unchanged: FAIL -- runtime unavailable: `/home/sumanth/.venvs/simready-ocp/bin/python -m pytest -q -p no:cacheprovider tests/test_occ_compat.py::test_pythonocc_exports_preserve_identity` -> 1 skipped; source audit confirms direct original-object exports, including wrappers' original pythonocc sources listed below.
- mutation: PASS -- disabled OCP mode assignment; `python -m pytest -q -p no:cacheprovider tests/test_occ_compat.py::test_analyzer_detects_duplicate_solid_interference` -> 1 failed; restored assignment -> 1 passed (same prescribed interpreter).
- regression-red: PASS -- added compatibility tests before implementation -> 21 failed, 5 passed; Bnd_Box.Get regression before adapter -> 1 failed with unregistered Bnd_Box::Limits.
- optional-helper-red-green: PASS -- controlled missing pythonocc iterator/topology modules made loader regressions fail (2 failed, 1 passed including unpatched backend assertion); optional loading restored pythonocc backend and compatibility suite -> 30 passed, 1 skipped.
- review: PASS -- self-review of complete diff (no helper workers permitted); `git diff --check` clean; thresholds and finding logic unchanged.
## Baseline
before: 14 failed, 451 passed, 28 skipped, 6 deselected, 4 warnings in 114.38s   after: 489 passed, 30 skipped, 6 deselected, 4 warnings in 120.57s (review fix; prior port 119.51s); checkpoint test skipped for missing torch, not counted as passed; pythonocc identity test skips; 3 new regression/backend cases replace 3 unconditional optional-helper availability cases.
## Deviations
- Coordinator approved replacing only UV-bounds test's direct imports and guarding checkpoint test's missing optional torch with importorskip; other direct-import tests untouched.
- Coordinator approved OCP-only TopologyExplorer, WireExplorer and TopTools_ListIteratorOfListOfShape wrappers (unique edges, face adjacency, ordered wire edges, More/Value/Next); pythonocc uses OCC.Extend.TopologyUtils and OCC.Core.TopTools originals.
- Added OCP-only BOPAlgo_ArgumentAnalyzer Set*Mode-to-property adapter and Bnd_Box.Get corner-to-tuple adapter: installed OCP exposes bool properties and an unregistered Bnd_Box::Limits return; pythonocc originals remain unwrapped.
- No new BRep_Tool statics were needed: audited all consumers; only existing Degenerated and Triangulation are called, both exercised on a meshed box; BRepExtrema and ShapeAnalysis use instance methods, not _s statics.
- Used supplied execution contract rather than creating a separate plan/ledger or review worker, respecting allowed paths and no-helper rule; scratch logs remain in /tmp/opencode-checks-ocp-port/.
- Review fix: TopTools_ListIteratorOfListOfShape is optional under pythonocc via getattr(..., None), retained in __all__ and supplied explicitly by OCP; guarded OCC.Extend.TopologyUtils import restores original None fallback; conditional identity/behavior tests now allow absent optional helpers.
## Questions
- none
## Not verified
- Pythonocc runtime/suite unavailable; all exports' pythonocc identity remains unexercised, with conditional identity test ready; source map below uses OCC.Core unless marked Extend (new names included explicitly).
- BOPAlgo: BOPAlgo_ArgumentAnalyzer; Bnd: Bnd_Box; BRep: BRep_Builder, BRep_Tool; BRepAdaptor: BRepAdaptor_Curve, BRepAdaptor_Curve2d, BRepAdaptor_Surface; BRepAlgoAPI: BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse; BRepCheck: BRepCheck_Analyzer; BRepClass3d: BRepClass3d_SolidClassifier; BRepExtrema: BRepExtrema_DistShapeShape.
- BRepGProp: BRepGProp_Face, brepgprop; BRepLProp: BRepLProp_SLProps; BRepMesh: BRepMesh_IncrementalMesh; BRepPrimAPI: BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder; GCPnts: GCPnts_AbscissaPoint; GeomAbs: GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_Cone, GeomAbs_Sphere, GeomAbs_Torus, GeomAbs_BSplineSurface, GeomAbs_BezierSurface; GeomLProp: GeomLProp_SLProps; GProp: GProp_GProps.
- IFSelect: IFSelect_RetDone; ShapeAnalysis: ShapeAnalysis_FreeBounds, ShapeAnalysis_Shell; ShapeFix: ShapeFix_Shape; STEPControl: STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer; TopAbs: TopAbs_EDGE, TopAbs_FACE, TopAbs_SOLID, TopAbs_OUT, TopAbs_REVERSED, TopAbs_FORWARD, TopAbs_WIRE; TopLoc: TopLoc_Location; TopExp: TopExp_Explorer, topexp; TopoDS: TopoDS_Shell, topods.
- TopTools: TopTools_IndexedDataMapOfShapeListOfShape, TopTools_IndexedMapOfShape, TopTools_ListIteratorOfListOfShape; gp: gp_Ax2, gp_Dir, gp_Pnt, gp_Vec; BRepBndLib: brepbndlib; BRepTools: breptools, breptools_UVBounds; OCC.Extend.TopologyUtils: TopologyExplorer, WireExplorer.
- Direct-import skipped coverage retained in tests/conftest.py (valid_step_file), test_checks_guards.py, test_copilot_tools_occ.py, test_generate_features.py, test_pipeline_safe.py, test_real_eval_regression.py; test_defect_head.py excluded by contract; real checkpoint execution needs torch.
