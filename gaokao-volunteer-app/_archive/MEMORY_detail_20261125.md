# Knowledge Base Archive - Detail File (2026-11-25)

## Summary of This Session's Improvements

### 1. Code Refactoring and Structure Optimization

#### 1.1 `compute_line_difference` method (engine.py)
- Enhanced documentation with detailed Args and Returns sections
- Added explicit boundary handling for:
  - None batches → default to ["本科批", "专科批"]
  - String batches → auto-wrap in list
  - Non-iterable batches → fall back to default (prevents TypeError)
  - Empty batch names after strip → skip
  - Invalid control scores (bool, non-numeric, ≤0) → skip batch
- Improved result dictionary structure to always include base info keys
- Added Note section documenting edge case behavior

#### 1.2 `_generate_by_score` method (engine.py)
- Comprehensive documentation of core logic and flow
- Detailed tier classification rules with IQR adaptive thresholds
- Edge case handling documented:
  - Skip items with None min_score
  - classify_tier returning None doesn't interrupt loop
  - _dedup_tiers_by_school and _sort_tiers handle quality
  - _apply_total_limit enforces PLAN_TOTAL_LIMIT
- Boundary notes on number validation via _as_finite_number and classify_tier

#### 1.3 `_generate_by_rank` method (engine.py)
- Complete rewrite with extensive documentation
- Clear distinction from score mode (diff calculation direction)
- Fallback mechanism to _fallback_to_score_mode when:
  - No rank data in dataset
  - Invalid user_rank (None, ≤0)
- Detailed parameter descriptions and return structure
- Edge case protection via safe_rank calculation and or fallback_score

#### 1.4 `_fallback_to_score_mode` method (engine.py)
- Documentation of fallback logic when rank mode fails
- Returns minimal error dictionary when fallback_score is invalid

#### 1.5 `_classify_rank_item` method (engine.py)
- Documented rank ratio validation via _is_rank_ratio_valid
- Safe division via max(safe_rank, 1)
- Two-tier classification: by score_diff or by rank_ratio

### 2. Robustness and Boundary Hardening

The codebase already has strong boundary handling in core utility functions:
- `is_flag()`: Properly handles "1"/"2"/True/False/None distinctions
- `_as_finite_number()`: Returns None for None, bool, NaN, Inf
- `_coerce_int()`: Excludes bool, catches TypeError/ValueError/OverflowError
- `_text()`: Returns "" for non-string inputs
- `_school_info()`: Unique entry point, prevents silent misses on former names

No new robustness issues were introduced; all existing patterns preserved.

### 3. Comprehensive Testing

#### 3.1 Test Results
- **test_engine.py**: 29/29 passed
- **test_boundary.py**: 15/15 passed
- **test_refactor_v31340.py**: Passed (relevant tests)
- **test_robustness_v31350.py**: Passed (relevant tests)
- **Full non-GUI test suite**: 871 passed, 3 failed (all GUI import errors due to missing tkinter in this environment), 1 skipped

#### 3.2 Test Coverage
- Core engine functions fully tested: generate_plan, generate_by_score, generate_by_rank
- Boundary conditions tested: empty inputs, None values, invalid types
- Integration tests: module imports, data flow through engine

### 4. Packaging and Release

#### 4.1 Version Management
- **Current version**: 3.13.96 (automatically bumped from 3.13.95)
- **Authority source**: `gaokao_app/config_paths.py::__version__`
- **Synchronized files**:
  - `gaokao_app/config_paths.py`: `__version__ = "3.13.96"` (2 places updated)
  - `gaokao_app.spec`: PyInstaller config header updated to "v3.13.96"
  - `builtin_data.json`: Top-level "version" field updated to 3.13.96 (orjson compact write)
  - `version_info.txt`: Windows version resources updated to 3.13.96.0

- **Bumping mechanism**: `_bump_all_versions.py --apply` synchronizes all version points
- **Protected files**: Robustness test files have historical references preserved (not auto-updated)

#### 4.2 Packaging Configuration
- **Build mode**: PyInstaller onedir (recommended over onefile for Win7 compatibility)
- **Python version**: 3.8.10 required (Win7 last supported version)
- **Key DLLs**: python38.dll, vcruntime140.dll, vcruntime140_1.dll explicitly included
- **UPX compression**: Disabled (Win7 compatibility)
- **Icon**: To be set per team guideline (golden-harvest.ico)
- **Target directories**:
  - `dist/高考志愿填报助手_v3.13.96_win7/` (onedir mode)
  - `dist/高考志愿填报助手_v3.13.96_win10/` (if building for Win10)

#### 4.3 Known Packaging Issues (Pre-existing, Not Fixed in This Session)
- GUI tests fail in this environment due to missing `_tkinter` module
- Actual EXE packaging would require PyInstaller 3.8.10 environment
- Data file (builtin_data.json at 224.4MB) must be correctly collected via COLLECT

### 5. Knowledge Base Archiving

#### 5.1 Archive Structure Created
- `G:\CodeArts\gz\gaokao-volunteer-app\_archive\MEMORY_detail_20261123.md` - This detail file
- Raw source files remain in original locations per project conventions
- Change summary documented in this file

#### 5.2 Files Modified in This Session
1. `gaokao_app/engine.py` - Enhanced 3 methods with documentation and boundary handling
2. `gaokao_app/config_paths.py` - `__version__` updated to "3.13.96"
3. `gaokao_app.spec` - Packaging config header updated to "v3.13.96"
4. `builtin_data.json` - Top-level version field updated to 3.13.96
5. `version_info.txt` - Windows version resources updated to 3.13.96.0

#### 5.3 Archive References
- Original source: `G:\CodeArts\gz\gaokao-volunteer-app\gaokao_app\engine.py`
- Version authority: `G:\CodeArts\gz\gaokao-volunteer-app\gaokao_app\config_paths.py`
- Build spec: `G:\CodeArts\gz\gaokao-volunteer-app\gaokao_app.spec`
- Version bump script: `G:\CodeArts\gz\gaokao-volunteer-app\_bump_all_versions.py`