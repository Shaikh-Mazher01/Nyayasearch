"""Legal core (v2.0): provisions, crosswalk, change detection, claim validation.

Design rule: automated checks never produce a *legal* conclusion on their own. Every result carries a
verification status, and `human_verified` can only come from a reviewer record (legal/review.py)."""
