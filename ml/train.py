"""Train and evaluate the PickForge draft win-probability model.

The source dataset contains final 3v3 teams and the set winner, but not bans
or the true pick order.  Training examples are therefore created by masking
final teams down to legal snake-draft stages.  This teaches the model to
estimate eventual win probability from a partial draft; it is not a causal
estimate of what would have happened under a different draft policy.

Evaluation is temporal: train on 17-20 Dec, validate on 21 Dec and test on
22 Dec for the bundled season-57 snapshot.  After model selection, the chosen
model family is retrained on all clean sets for serving.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "shared"))

from pickforge_core.features import FeatureBuilder, StatsBundle  # noqa: E402

NAME_COLS = [f"t{t}_b{i}_name" for t in (1, 2) for i in range(3)]
# Counts after each pick for [enemy-first, ally-first].
STAGE_COUNTS = np.array(
    [
        [[0, 0], [0, 1], [1, 1], [2, 1], [2, 2], [2, 3], [3, 3]],
        [[0, 0], [1, 0], [1, 1], [1, 2], [2, 2], [3, 2], [3, 3]],
    ],
    dtype=np.int32,
)


@dataclass
class Dataset:
    maps: list[str]
    modes: list[str]
    brawlers: list[str]
    map_idx: np.ndarray
    team1: np.ndarray
    team2: np.ndarray
    winner: np.ndarray  # 1 or 2
    avg_elo: np.ndarray
    dates: np.ndarray  # YYYYMMDD as int


def load_dataset(path: Path) -> Dataset:
    columns = ["battle_time", "mode", "map", "record", "avg_elo"] + NAME_COLS
    df = pq.read_table(path, columns=columns).to_pandas()
    raw_rows = len(df)

    def winner_team(record: str) -> int:
        t1 = record.count("T1")
        t2 = record.count("T2")
        return 1 if t1 > t2 else 2 if t2 > t1 else 0

    df["winner"] = df["record"].map(winner_team)
    df["games_in_set"] = df["record"].str.count("-") + 1
    names = df[NAME_COLS].to_numpy()
    df["has_duplicate"] = [len(set(row)) < 6 for row in names]
    clean = df[(df.winner != 0) & (df.games_in_set >= 2) & (~df.has_duplicate)].copy()
    print(f"Loaded {raw_rows:,} raw sets; kept {len(clean):,} clean draft-format sets")

    maps = sorted(clean["map"].unique().tolist())
    mode_by_map = clean.groupby("map")["mode"].first().to_dict()
    modes = [str(mode_by_map[name]) for name in maps]
    brawlers = sorted(pd.unique(clean[NAME_COLS].to_numpy().ravel()).tolist())
    map_to_idx = {name: i for i, name in enumerate(maps)}
    brawler_to_idx = {name: i for i, name in enumerate(brawlers)}

    codes = np.vectorize(brawler_to_idx.get)(clean[NAME_COLS].to_numpy()).astype(np.int32)
    battle_time = clean["battle_time"].astype(str)
    dates = battle_time.str.slice(0, 8).astype(int).to_numpy(dtype=np.int32)

    return Dataset(
        maps=maps,
        modes=modes,
        brawlers=brawlers,
        map_idx=clean["map"].map(map_to_idx).to_numpy(dtype=np.int32),
        team1=codes[:, :3],
        team2=codes[:, 3:],
        winner=clean["winner"].to_numpy(dtype=np.int32),
        avg_elo=clean["avg_elo"].to_numpy(dtype=np.float32),
        dates=dates,
    )


def compute_stats(data: Dataset, indices: np.ndarray, data_version: str) -> StatsBundle:
    m = len(data.maps)
    b = len(data.brawlers)
    map_idx = data.map_idx[indices]
    team1 = data.team1[indices]
    team2 = data.team2[indices]
    t1_win = (data.winner[indices] == 1).astype(np.float64)
    t2_win = 1.0 - t1_win

    map_sets = np.bincount(map_idx, minlength=m).astype(np.int64)
    map_picks = np.zeros((m, b), dtype=np.int64)
    map_wins = np.zeros((m, b), dtype=np.int64)
    for team, wins in ((team1, t1_win), (team2, t2_win)):
        for slot in range(3):
            flat = map_idx * b + team[:, slot]
            map_picks += np.bincount(flat, minlength=m * b).reshape(m, b)
            map_wins += np.bincount(flat, weights=wins, minlength=m * b).reshape(m, b).astype(np.int64)

    matchup_games = np.zeros((m, b, b), dtype=np.int64)
    matchup_wins = np.zeros((m, b, b), dtype=np.float64)
    for i in range(3):
        for j in range(3):
            # Team 1 brawler vs team 2 brawler.
            flat = (map_idx * b + team1[:, i]) * b + team2[:, j]
            matchup_games += np.bincount(flat, minlength=m * b * b).reshape(m, b, b)
            matchup_wins += np.bincount(flat, weights=t1_win, minlength=m * b * b).reshape(m, b, b)
            # Reverse fixture.
            flat = (map_idx * b + team2[:, j]) * b + team1[:, i]
            matchup_games += np.bincount(flat, minlength=m * b * b).reshape(m, b, b)
            matchup_wins += np.bincount(flat, weights=t2_win, minlength=m * b * b).reshape(m, b, b)

    synergy_games = np.zeros((m, b, b), dtype=np.int64)
    synergy_wins = np.zeros((m, b, b), dtype=np.float64)
    for team, wins in ((team1, t1_win), (team2, t2_win)):
        for i, j in ((0, 1), (0, 2), (1, 2)):
            for a, c in ((team[:, i], team[:, j]), (team[:, j], team[:, i])):
                flat = (map_idx * b + a) * b + c
                synergy_games += np.bincount(flat, minlength=m * b * b).reshape(m, b, b)
                synergy_wins += np.bincount(flat, weights=wins, minlength=m * b * b).reshape(m, b, b)

    def smoothed(wins: np.ndarray, games: np.ndarray, alpha: float) -> np.ndarray:
        return ((wins + alpha / 2.0) / (games + alpha)).astype(np.float32)

    return StatsBundle(
        maps=data.maps,
        modes=data.modes,
        brawlers=data.brawlers,
        map_sets=map_sets,
        map_picks=map_picks,
        map_wins=map_wins,
        map_win_rate=smoothed(map_wins, map_picks, 200.0),
        map_pick_rate=(map_picks / np.maximum(map_sets[:, None], 1)).astype(np.float32),
        matchup_games=matchup_games,
        matchup_win_rate=smoothed(matchup_wins, matchup_games, 100.0),
        synergy_games=synergy_games,
        synergy_win_rate=smoothed(synergy_wins, synergy_games, 100.0),
        data_version=data_version,
    )


def generate_examples(
    data: Dataset,
    indices: np.ndarray,
    rng: np.random.Generator,
    stage_min: int = 1,
    stage_max: int = 6,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    n = len(indices)
    ally_is_t1 = rng.random(n) < 0.5
    first_pick_ally = rng.random(n) < 0.5
    stage = rng.integers(stage_min, stage_max + 1, size=n)
    counts = STAGE_COUNTS[first_pick_ally.astype(int), stage]
    ally_count = counts[:, 0]
    enemy_count = counts[:, 1]

    ally_final = np.where(ally_is_t1[:, None], data.team1[indices], data.team2[indices])
    enemy_final = np.where(ally_is_t1[:, None], data.team2[indices], data.team1[indices])

    def masked_team(final: np.ndarray, count: np.ndarray) -> np.ndarray:
        order = np.argsort(rng.random(final.shape), axis=1)
        shuffled = np.take_along_axis(final, order, axis=1)
        slots = np.arange(3)[None, :]
        return np.where(slots < count[:, None], shuffled, -1).astype(np.int32)

    ally = masked_team(ally_final, ally_count)
    enemy = masked_team(enemy_final, enemy_count)
    ally_won = np.where(ally_is_t1, data.winner[indices] == 1, data.winner[indices] == 2)
    return (
        data.map_idx[indices].astype(np.int32),
        ally,
        enemy,
        np.where(first_pick_ally, 1.0, -1.0).astype(np.float32),
        data.avg_elo[indices].astype(np.float32),
        ally_won.astype(np.int32),
    )


def metrics(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return {
        "log_loss": float(log_loss(y, p)),
        "brier": float(brier_score_loss(y, p)),
        "roc_auc": float(roc_auc_score(y, p)),
        "accuracy": float(accuracy_score(y, p >= 0.5)),
    }


def predict_logistic(
    model: SGDClassifier,
    builder: FeatureBuilder,
    data: Dataset,
    indices: np.ndarray,
    seed: int,
) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    probabilities: list[np.ndarray] = []
    labels: list[np.ndarray] = []
    for start in range(0, len(indices), 100_000):
        chunk = indices[start : start + 100_000]
        map_idx, ally, enemy, first, elo, y = generate_examples(data, chunk, rng)
        matrix = builder.sparse_features(map_idx, ally, enemy, first, elo)
        probabilities.append(model.predict_proba(matrix)[:, 1])
        labels.append(y)
    return np.concatenate(labels), np.concatenate(probabilities)


def train_logistic(
    builder: FeatureBuilder,
    data: Dataset,
    indices: np.ndarray,
    epochs: int,
    seed: int,
) -> SGDClassifier:
    model = SGDClassifier(
        loss="log_loss",
        penalty="l2",
        alpha=2e-5,
        max_iter=1,
        tol=None,
        learning_rate="optimal",
        average=True,
        random_state=seed,
        n_jobs=1,
    )
    rng = np.random.default_rng(seed)
    classes = np.array([0, 1])
    for epoch in range(epochs):
        shuffled = rng.permutation(indices)
        for start in range(0, len(shuffled), 100_000):
            chunk = shuffled[start : start + 100_000]
            map_idx, ally, enemy, first, elo, y = generate_examples(data, chunk, rng)
            matrix = builder.sparse_features(map_idx, ally, enemy, first, elo)
            model.partial_fit(matrix, y, classes=classes)
        print(f"  logistic epoch {epoch + 1}/{epochs} complete")
    return model


def dense_dataset(
    builder: FeatureBuilder,
    data: Dataset,
    indices: np.ndarray,
    seed: int,
) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    features: list[np.ndarray] = []
    labels: list[np.ndarray] = []
    for start in range(0, len(indices), 100_000):
        chunk = indices[start : start + 100_000]
        map_idx, ally, enemy, first, elo, y = generate_examples(data, chunk, rng)
        features.append(builder.dense_features(map_idx, ally, enemy, first, elo))
        labels.append(y)
    return np.concatenate(features), np.concatenate(labels)


def heuristic_scores(
    builder: FeatureBuilder,
    data: Dataset,
    indices: np.ndarray,
    seed: int,
) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    scores: list[np.ndarray] = []
    labels: list[np.ndarray] = []
    for start in range(0, len(indices), 100_000):
        chunk = indices[start : start + 100_000]
        map_idx, ally, enemy, first, elo, y = generate_examples(data, chunk, rng)
        scores.append(builder.heuristic_probability(map_idx, ally, enemy, first, elo))
        labels.append(y)
    return np.concatenate(labels), np.concatenate(scores)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        type=Path,
        default=PROJECT_ROOT.parent / "brawl-draft" / "data" / "season57.parquet",
    )
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "data" / "artifacts")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--hgb-sample", type=int, default=500_000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    started = time.time()
    data = load_dataset(args.input)
    all_indices = np.arange(len(data.map_idx))
    train_idx = all_indices[data.dates <= 20261220]
    val_idx = all_indices[data.dates == 20261221]
    test_idx = all_indices[data.dates >= 20261222]
    print(f"Temporal split: train={len(train_idx):,} validation={len(val_idx):,} test={len(test_idx):,}")

    print("Computing training-period aggregate statistics...")
    train_stats = compute_stats(data, train_idx, "season57-train-through-2026-12-20")
    train_builder = FeatureBuilder(train_stats)

    print("Training sparse logistic regression...")
    logistic = train_logistic(train_builder, data, train_idx, args.epochs, args.seed)
    y_val, p_val_logistic = predict_logistic(logistic, train_builder, data, val_idx, args.seed + 1)
    y_test, p_test_logistic = predict_logistic(logistic, train_builder, data, test_idx, args.seed + 2)
    logistic_metrics = {
        "validation": metrics(y_val, p_val_logistic),
        "test": metrics(y_test, p_test_logistic),
    }
    print("Logistic:", json.dumps(logistic_metrics, indent=2))

    print("Training histogram gradient boosting...")
    rng = np.random.default_rng(args.seed + 3)
    hgb_idx = rng.choice(train_idx, size=min(args.hgb_sample, len(train_idx)), replace=False)
    x_hgb, y_hgb = dense_dataset(train_builder, data, hgb_idx, args.seed + 4)
    hgb = HistGradientBoostingClassifier(
        max_iter=250,
        learning_rate=0.06,
        max_leaf_nodes=31,
        min_samples_leaf=100,
        l2_regularization=0.1,
        random_state=args.seed,
    )
    hgb.fit(x_hgb, y_hgb)
    x_val, y_val_hgb = dense_dataset(train_builder, data, val_idx, args.seed + 1)
    x_test, y_test_hgb = dense_dataset(train_builder, data, test_idx, args.seed + 2)
    p_val_hgb = hgb.predict_proba(x_val)[:, 1]
    p_test_hgb = hgb.predict_proba(x_test)[:, 1]
    hgb_metrics = {
        "validation": metrics(y_val_hgb, p_val_hgb),
        "test": metrics(y_test_hgb, p_test_hgb),
    }
    print("HistGradientBoosting:", json.dumps(hgb_metrics, indent=2))

    # The two model families make different errors: sparse logistic regression
    # captures identity/interactions, while gradient boosting captures
    # nonlinear aggregate effects.  Evaluate a simple equal-weight ensemble.
    ensemble_metrics = {
        "validation": metrics(y_val, 0.5 * (p_val_logistic + p_val_hgb)),
        "test": metrics(y_test, 0.5 * (p_test_logistic + p_test_hgb)),
    }
    print("Ensemble:", json.dumps(ensemble_metrics, indent=2))

    print("Calibrating current heuristic on validation data...")
    y_val_h, score_val = heuristic_scores(train_builder, data, val_idx, args.seed + 1)
    y_test_h, score_test = heuristic_scores(train_builder, data, test_idx, args.seed + 2)
    calibrator = LogisticRegression(max_iter=1000)
    calibrator.fit(score_val.reshape(-1, 1), y_val_h)
    heuristic_metrics = {
        "validation": metrics(y_val_h, calibrator.predict_proba(score_val.reshape(-1, 1))[:, 1]),
        "test": metrics(y_test_h, calibrator.predict_proba(score_test.reshape(-1, 1))[:, 1]),
        "calibration": {
            "coef": float(calibrator.coef_[0, 0]),
            "intercept": float(calibrator.intercept_[0]),
        },
    }
    print("Heuristic:", json.dumps(heuristic_metrics, indent=2))

    candidates = {
        "logistic_sparse": logistic_metrics,
        "hist_gradient_boosting": hgb_metrics,
        "ensemble_logistic_hgb": ensemble_metrics,
    }
    selected = min(candidates, key=lambda name: candidates[name]["validation"]["log_loss"])
    print(f"Selected model by validation log loss: {selected}")

    print("Computing all-data statistics and retraining selected model for serving...")
    final_stats = compute_stats(data, all_indices, "season57-2026-12-17-to-2026-12-22")
    final_builder = FeatureBuilder(final_stats)
    args.output.mkdir(parents=True, exist_ok=True)
    final_stats.save(args.output / "stats.npz")

    if selected in {"logistic_sparse", "ensemble_logistic_hgb"}:
        final_logistic = train_logistic(
            final_builder, data, all_indices, args.epochs, args.seed + 10
        )
        coef = final_logistic.coef_[0].astype(np.float64)
        # SGDClassifier with average=True stores averaged coefficients in
        # coef_/intercept_ after partial_fit in supported sklearn versions.
        np.savez_compressed(
            args.output / "model.npz",
            coef=coef,
            intercept=np.array(float(final_logistic.intercept_[0])),
        )
    elif (args.output / "model.npz").exists():
        (args.output / "model.npz").unlink()

    if selected in {"hist_gradient_boosting", "ensemble_logistic_hgb"}:
        rng = np.random.default_rng(args.seed + 11)
        final_idx = rng.choice(
            all_indices, size=min(args.hgb_sample, len(all_indices)), replace=False
        )
        x_final, y_final = dense_dataset(final_builder, data, final_idx, args.seed + 12)
        final_hgb = HistGradientBoostingClassifier(
            max_iter=250,
            learning_rate=0.06,
            max_leaf_nodes=31,
            min_samples_leaf=100,
            l2_regularization=0.1,
            random_state=args.seed,
        )
        final_hgb.fit(x_final, y_final)
        joblib.dump(final_hgb, args.output / "model.joblib")
    elif (args.output / "model.joblib").exists():
        (args.output / "model.joblib").unlink()

    metadata = {
        "model_version": "pickforge-ml-v1",
        "data_version": final_stats.data_version,
        "selected_model": selected,
        "trained_at_utc": pd.Timestamp.now("UTC").isoformat(),
        "source": "EliF77/brawlstars-ranked season57 (MIT), derived from the public Brawl Stars API",
        "clean_sets": int(len(all_indices)),
        "maps": len(data.maps),
        "brawlers": len(data.brawlers),
        "temporal_split": {
            "train_through": "2026-12-20",
            "validation": "2026-12-21",
            "test_from": "2026-12-22",
            "train_sets": int(len(train_idx)),
            "validation_sets": int(len(val_idx)),
            "test_sets": int(len(test_idx)),
        },
        "metrics": {
            "logistic_sparse": logistic_metrics,
            "hist_gradient_boosting": hgb_metrics,
            "ensemble_logistic_hgb": ensemble_metrics,
            "heuristic_50_35_15": heuristic_metrics,
        },
        "feature_version": 1,
        "limitations": [
            "Historical bans and true pick order are absent; partial drafts are generated by masking final teams.",
            "The model estimates eventual win probability under historical drafting behaviour, not a causal effect.",
            "The crawl sample is not uniform and the meta can shift after balance changes.",
            "Bans are treated as exclusions, not learned model features.",
        ],
    }
    with open(args.output / "metadata.json", "w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2)

    print(f"Saved artifacts to {args.output} in {time.time() - started:.1f}s")


if __name__ == "__main__":
    main()
