# 调度层统一方案 · unified-plan

> 由 `Engine.fuse()` 对 61 技能融合产出，单一方案、结束即释放。

- run state: done
- released: True / zero-residue: None
- plan steps: 50
- redundancy groups: 2

```json
{
  "engine_version": "2.2.0",
  "system": {
    "version": "2.2.0",
    "layers": [
      "capability",
      "dispatch",
      "release"
    ],
    "contracts": 52,
    "active_reservations": 0,
    "trace_events": 16,
    "circuit_open": false,
    "doctor": {
      "version": "2.2.0",
      "layers": [
        "capability",
        "dispatch",
        "release"
      ],
      "stages": [
        "load",
        "compare",
        "fuse",
        "execute",
        "release"
      ],
      "auto_trigger_threshold": 2,
      "contract": {
        "enforce": true,
        "mutex_enabled": true,
        "strict": false
      },
      "semantic": {
        "enabled": true,
        "weight_lexical": 0.6,
        "weight_ngram": 0.4
      },
      "guard": {
        "circuit": {
          "state": "closed",
          "consecutive_failures": 0
        },
        "timeout_seconds": 30.0,
        "timeout_strict": true,
        "fallback_enabled": true
      },
      "quota": {
        "limits": {
          "gpu_memory": 4096.0,
          "cpu": 8.0,
          "processes": 16.0,
          "handles": 256.0
        },
        "usage": {
          "gpu_memory": 0.0,
          "cpu": 0.0,
          "processes": 0.0,
          "handles": 0.0
        }
      },
      "runtime_state": "G:\\GZ\\WorkBuddy-gz\\_skill_scan\\.fusion_ws\\runtime_state.json",
      "trace": {
        "total": 16,
        "failed": 0,
        "run_id": "6f1b1dd5b099"
      },
      "release_stages": [
        "package",
        "normalize",
        "test",
        "deploy",
        "archive"
      ]
    }
  },
  "run_state": "done",
  "steps": 50
}
```