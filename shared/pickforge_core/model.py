from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

import joblib
import numpy as np

from .features import FeatureBuilder, StatsBundle


class DraftModel:
    """Serving wrapper for the selected PickForge model.

    Supported artifacts:
    - logistic_sparse: coefficients stored in model.npz and evaluated with
      NumPy/SciPy only.
    - hist_gradient_boosting: a scikit-learn estimator stored with joblib.
    - ensemble_logistic_hgb: equal-weight average of the two models above.
    """

    def __init__(self, artifact_dir: str | Path):
        self.artifact_dir = Path(artifact_dir)
        self.stats = StatsBundle.load(self.artifact_dir / "stats.npz")
        self.features = FeatureBuilder(self.stats)
        with open(self.artifact_dir / "metadata.json", "r", encoding="utf-8") as handle:
            self.metadata = json.load(handle)
        self.model_type = self.metadata["selected_model"]
        self.model_version = self.metadata.get("model_version", "pickforge-ml-v1")
        self.data_version = self.metadata.get("data_version", self.stats.data_version)
        self._coef: np.ndarray | None = None
        self._intercept = 0.0
        self._estimator = None

        if self.model_type in {"logistic_sparse", "ensemble_logistic_hgb"}:
            with np.load(self.artifact_dir / "model.npz", allow_pickle=False) as data:
                self._coef = data["coef"].astype(np.float64)
                self._intercept = float(data["intercept"])
        if self.model_type in {"hist_gradient_boosting", "ensemble_logistic_hgb"}:
            self._estimator = joblib.load(self.artifact_dir / "model.joblib")
        if self.model_type not in {
            "logistic_sparse",
            "hist_gradient_boosting",
            "ensemble_logistic_hgb",
        }:
            raise ValueError(f"Unsupported model type: {self.model_type}")

    def predict_arrays(
        self,
        map_idx: np.ndarray,
        ally: np.ndarray,
        enemy: np.ndarray,
        first_pick_ally: np.ndarray,
        avg_elo: np.ndarray,
    ) -> np.ndarray:
        predictions: list[np.ndarray] = []
        if self.model_type in {"logistic_sparse", "ensemble_logistic_hgb"}:
            matrix = self.features.sparse_features(map_idx, ally, enemy, first_pick_ally, avg_elo)
            logits = matrix.dot(self._coef) + self._intercept
            predictions.append(1.0 / (1.0 + np.exp(-np.clip(logits, -35, 35))))
        if self.model_type in {"hist_gradient_boosting", "ensemble_logistic_hgb"}:
            dense = self.features.dense_features(map_idx, ally, enemy, first_pick_ally, avg_elo)
            predictions.append(self._estimator.predict_proba(dense)[:, 1])
        return np.mean(predictions, axis=0)

    def predict_state(
        self,
        map_name: str,
        ally_names: Sequence[str],
        enemy_names: Sequence[str],
        first_pick_ally: bool | None,
        avg_elo: float = 14.66,
    ) -> float:
        arrays = self.features.single_state_arrays(
            map_name, ally_names, enemy_names, first_pick_ally, avg_elo
        )
        return float(self.predict_arrays(*arrays)[0])

    def predict_candidates(
        self,
        map_name: str,
        ally_names: Sequence[str],
        enemy_names: Sequence[str],
        candidate_names: Sequence[str],
        first_pick_ally: bool | None,
        avg_elo: float = 14.66,
    ) -> np.ndarray:
        """Predict ally win probability after adding each candidate to ally."""
        if len(ally_names) >= 3:
            raise ValueError("Ally team is already complete")
        map_idx_one, ally_one, enemy_one, first_one, elo_one = self.features.single_state_arrays(
            map_name, ally_names, enemy_names, first_pick_ally, avg_elo
        )
        n = len(candidate_names)
        map_idx = np.repeat(map_idx_one, n)
        ally = np.repeat(ally_one, n, axis=0)
        enemy = np.repeat(enemy_one, n, axis=0)
        first = np.repeat(first_one, n)
        elo = np.repeat(elo_one, n)
        slot = len(ally_names)
        ally[:, slot] = self.features.encode_brawlers(candidate_names)
        return self.predict_arrays(map_idx, ally, enemy, first, elo)
