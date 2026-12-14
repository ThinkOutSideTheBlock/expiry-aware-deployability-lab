# Reference-to-Model Mapping

This directory documents the mapping decision for the Centrifuge v3.3.0 reference fixtures against the existing v0.3.0 receivables simulator.

The canonical machine-readable inventory is generated under `outputs/v0.4.0-reference-integration/model_mapping/` by `scripts/validate_v040_reference_model_mapping.py`.

**Result:** all 81 reference observations are explicitly classified `NO_EQUIVALENT` at the business-state level. Five architecture-level correspondences are classified `PARTIAL` and are metadata/design analogies only. There are no direct behavioral-equivalence claims.

The important distinctions are between receivable payment settlement and vault redemption, receivable claim state and investor request state, and generic message metadata versus protocol-specific callback semantics.

See `docs/V0.4.0_REFERENCE_MODEL_MAPPING_DESIGN.md` and `REFERENCE_MODEL_MAPPING_LIMITS.md`.
