from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
from scipy import sparse


@dataclass
class StatsBundle:
    """Precomputed draft statistics used for features and explanations.

    All win-rate arrays are Bayesian-smoothed toward 50%.  The matchup and
    synergy tensors are indexed as [map, brawler_a, brawler_b].
    """

    maps: list[str]
    modes: list[str]
    brawlers: list[str]
    map_sets: np.ndarray
    map_picks: np.ndarray
    map_wins: np.ndarray
    map_win_rate: np.ndarray
    map_pick_rate: np.ndarray
    matchup_games: np.ndarray
    matchup_win_rate: np.ndarray
    synergy_games: np.ndarray
    synergy_win_rate: np.ndarray
    data_version: str = "season57-2026-12-22"

    @property
    def n_maps(self) -> int:
        return len(self.maps)

    @property
    def n_brawlers(self) -> int:
        return len(self.brawlers)

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            maps=np.array(self.maps),
            modes=np.array(self.modes),
            brawlers=np.array(self.brawlers),
            map_sets=self.map_sets,
            map_picks=self.map_picks,
            map_wins=self.map_wins,
            map_win_rate=self.map_win_rate,
            map_pick_rate=self.map_pick_rate,
            matchup_games=self.matchup_games,
            matchup_win_rate=self.matchup_win_rate,
            synergy_games=self.synergy_games,
            synergy_win_rate=self.synergy_win_rate,
            data_version=np.array(self.data_version),
        )

    @classmethod
    def load(cls, path: str | Path) -> "StatsBundle":
        with np.load(path, allow_pickle=False) as data:
            return cls(
                maps=[str(x) for x in data["maps"]],
                modes=[str(x) for x in data["modes"]],
                brawlers=[str(x) for x in data["brawlers"]],
                map_sets=data["map_sets"],
                map_picks=data["map_picks"],
                map_wins=data["map_wins"],
                map_win_rate=data["map_win_rate"],
                map_pick_rate=data["map_pick_rate"],
                matchup_games=data["matchup_games"],
                matchup_win_rate=data["matchup_win_rate"],
                synergy_games=data["synergy_games"],
                synergy_win_rate=data["synergy_win_rate"],
                data_version=str(data["data_version"]),
            )


class FeatureBuilder:
    """Builds model features for partial and complete drafts.

    The sparse representation deliberately contains antisymmetric team
    features: swapping ally/enemy negates the brawler, synergy and matchup
    identity features.  Aggregate features are also expressed as team
    differences where possible.
    """

    aggregate_dim = 24

    def __init__(self, stats: StatsBundle):
        self.stats = stats
        self.map_to_idx = {name: i for i, name in enumerate(stats.maps)}
        self.brawler_to_idx = {name: i for i, name in enumerate(stats.brawlers)}
        b = stats.n_brawlers
        self.pair_count = b * (b - 1) // 2
        self._pair_index = np.full((b, b), -1, dtype=np.int32)
        idx = 0
        for a in range(b):
            for c in range(a + 1, b):
                self._pair_index[a, c] = idx
                self._pair_index[c, a] = idx
                idx += 1

        m = stats.n_maps
        self.offset_map = self.aggregate_dim
        self.offset_brawler = self.offset_map + m
        self.offset_map_brawler = self.offset_brawler + b
        self.offset_synergy = self.offset_map_brawler + m * b
        self.offset_matchup = self.offset_synergy + self.pair_count
        self.sparse_dim = self.offset_matchup + self.pair_count
        self.dense_dim = self.aggregate_dim + m + b

    def encode_brawlers(self, names: Iterable[str]) -> list[int]:
        out: list[int] = []
        for name in names:
            key = name.strip().upper()
            if key not in self.brawler_to_idx:
                raise ValueError(f"Unknown brawler: {name}")
            out.append(self.brawler_to_idx[key])
        return out

    def aggregate_features(
        self,
        map_idx: np.ndarray,
        ally: np.ndarray,
        enemy: np.ndarray,
        first_pick_ally: np.ndarray,
        avg_elo: np.ndarray,
    ) -> np.ndarray:
        """Vectorised aggregate features.

        ally/enemy are int arrays with shape (n, 3), padded with -1.
        """
        stats = self.stats
        n = len(map_idx)
        ally_mask = ally >= 0
        enemy_mask = enemy >= 0
        ally_count = ally_mask.sum(axis=1).astype(np.float32)
        enemy_count = enemy_mask.sum(axis=1).astype(np.float32)

        def masked_team_values(values: np.ndarray, team: np.ndarray, mask: np.ndarray):
            safe = np.where(mask, team, 0)
            gathered = values[map_idx[:, None], safe].astype(np.float32)
            gathered = np.where(mask, gathered, 0.0)
            count = np.maximum(mask.sum(axis=1), 1)
            mean = gathered.sum(axis=1) / count
            # For empty teams use neutral values; presence indicators below
            # let the model distinguish missing from genuinely neutral.
            return mean, gathered

        ally_wr, ally_wr_slots = masked_team_values(stats.map_win_rate, ally, ally_mask)
        enemy_wr, enemy_wr_slots = masked_team_values(stats.map_win_rate, enemy, enemy_mask)
        ally_pr, _ = masked_team_values(stats.map_pick_rate, ally, ally_mask)
        enemy_pr, _ = masked_team_values(stats.map_pick_rate, enemy, enemy_mask)

        ally_wr = np.where(ally_count > 0, ally_wr, 0.5)
        enemy_wr = np.where(enemy_count > 0, enemy_wr, 0.5)
        ally_pr = np.where(ally_count > 0, ally_pr, 0.0)
        enemy_pr = np.where(enemy_count > 0, enemy_pr, 0.0)

        # Matchup mean over every ally/enemy pair.
        matchup_sum = np.zeros(n, dtype=np.float32)
        matchup_min = np.full(n, 0.5, dtype=np.float32)
        pair_count = np.zeros(n, dtype=np.float32)
        for i in range(3):
            for j in range(3):
                valid = ally_mask[:, i] & enemy_mask[:, j]
                if not valid.any():
                    continue
                vals = stats.matchup_win_rate[
                    map_idx,
                    np.where(valid, ally[:, i], 0),
                    np.where(valid, enemy[:, j], 0),
                ].astype(np.float32)
                matchup_sum += np.where(valid, vals, 0.0)
                matchup_min = np.where(
                    valid & (pair_count == 0), vals, np.minimum(matchup_min, np.where(valid, vals, 1.0))
                )
                pair_count += valid.astype(np.float32)
        matchup_mean = np.where(pair_count > 0, matchup_sum / np.maximum(pair_count, 1), 0.5)
        matchup_min = np.where(pair_count > 0, matchup_min, 0.5)

        def synergy_mean(team: np.ndarray, mask: np.ndarray) -> np.ndarray:
            total = np.zeros(n, dtype=np.float32)
            count = np.zeros(n, dtype=np.float32)
            for i, j in ((0, 1), (0, 2), (1, 2)):
                valid = mask[:, i] & mask[:, j]
                vals = stats.synergy_win_rate[
                    map_idx,
                    np.where(valid, team[:, i], 0),
                    np.where(valid, team[:, j], 0),
                ].astype(np.float32)
                total += np.where(valid, vals, 0.0)
                count += valid.astype(np.float32)
            return np.where(count > 0, total / np.maximum(count, 1), 0.5)

        ally_syn = synergy_mean(ally, ally_mask)
        enemy_syn = synergy_mean(enemy, enemy_mask)

        def masked_std(slots: np.ndarray, mask: np.ndarray, mean: np.ndarray) -> np.ndarray:
            count = np.maximum(mask.sum(axis=1), 1)
            var = np.where(mask, (slots - mean[:, None]) ** 2, 0.0).sum(axis=1) / count
            return np.sqrt(var).astype(np.float32)

        ally_wr_std = masked_std(ally_wr_slots, ally_mask, ally_wr)
        enemy_wr_std = masked_std(enemy_wr_slots, enemy_mask, enemy_wr)

        # Snake order determines whose turn is next for the common states.
        # This is a soft feature only; the API also accepts explicit turn data
        # for display and validation.
        total_picks = ally_count + enemy_count
        next_turn_ally = np.zeros(n, dtype=np.float32)
        sequence_ally_first = np.array([1, 0, 0, 1, 1, 0], dtype=np.float32)
        sequence_enemy_first = 1.0 - sequence_ally_first
        stage_idx = np.clip(total_picks.astype(int), 0, 5)
        next_turn_ally = np.where(
            first_pick_ally > 0,
            sequence_ally_first[stage_idx],
            np.where(first_pick_ally < 0, sequence_enemy_first[stage_idx], 0.5),
        )
        next_turn_ally = np.where(total_picks >= 6, 0.5, next_turn_ally)

        elo_norm = np.clip((avg_elo.astype(np.float32) - 14.66) / 1.21, -3, 3)

        features = np.column_stack(
            [
                ally_count / 3.0,
                enemy_count / 3.0,
                (ally_count - enemy_count) / 3.0,
                total_picks / 6.0,
                first_pick_ally.astype(np.float32),
                next_turn_ally,
                elo_norm,
                ally_wr,
                enemy_wr,
                ally_wr - enemy_wr,
                ally_pr,
                enemy_pr,
                ally_pr - enemy_pr,
                matchup_mean,
                matchup_min,
                ally_syn,
                enemy_syn,
                ally_syn - enemy_syn,
                ally_wr_std,
                enemy_wr_std,
                (ally_count > 0).astype(np.float32),
                (enemy_count > 0).astype(np.float32),
                (pair_count > 0).astype(np.float32),
                ((ally_count >= 2) | (enemy_count >= 2)).astype(np.float32),
            ]
        ).astype(np.float32)
        assert features.shape == (n, self.aggregate_dim)
        return features

    def sparse_features(
        self,
        map_idx: np.ndarray,
        ally: np.ndarray,
        enemy: np.ndarray,
        first_pick_ally: np.ndarray,
        avg_elo: np.ndarray,
    ) -> sparse.csr_matrix:
        n = len(map_idx)
        aggregate = self.aggregate_features(map_idx, ally, enemy, first_pick_ally, avg_elo)
        rows: list[np.ndarray] = []
        cols: list[np.ndarray] = []
        vals: list[np.ndarray] = []
        row_base = np.arange(n, dtype=np.int32)

        # Dense aggregate block as sparse entries.
        for j in range(self.aggregate_dim):
            rows.append(row_base)
            cols.append(np.full(n, j, dtype=np.int32))
            vals.append(aggregate[:, j])

        # Map one-hot.
        rows.append(row_base)
        cols.append((self.offset_map + map_idx).astype(np.int32))
        vals.append(np.ones(n, dtype=np.float32))

        b = self.stats.n_brawlers

        def add_team_identity(team: np.ndarray, sign: float) -> None:
            for slot in range(3):
                valid = team[:, slot] >= 0
                if not valid.any():
                    continue
                r = row_base[valid]
                code = team[valid, slot].astype(np.int32)
                rows.append(r)
                cols.append(self.offset_brawler + code)
                vals.append(np.full(valid.sum(), sign, dtype=np.float32))
                rows.append(r)
                cols.append(self.offset_map_brawler + map_idx[valid].astype(np.int32) * b + code)
                vals.append(np.full(valid.sum(), sign, dtype=np.float32))

        add_team_identity(ally, 1.0)
        add_team_identity(enemy, -1.0)

        def add_synergy(team: np.ndarray, sign: float) -> None:
            for i, j in ((0, 1), (0, 2), (1, 2)):
                valid = (team[:, i] >= 0) & (team[:, j] >= 0)
                if not valid.any():
                    continue
                pair = self._pair_index[team[valid, i], team[valid, j]].astype(np.int32)
                rows.append(row_base[valid])
                cols.append(self.offset_synergy + pair)
                vals.append(np.full(valid.sum(), sign, dtype=np.float32))

        add_synergy(ally, 1.0)
        add_synergy(enemy, -1.0)

        # Oriented matchup pairs: a-vs-b is the negative of b-vs-a.
        for i in range(3):
            for j in range(3):
                valid = (ally[:, i] >= 0) & (enemy[:, j] >= 0)
                if not valid.any():
                    continue
                a = ally[valid, i]
                c = enemy[valid, j]
                pair = self._pair_index[a, c].astype(np.int32)
                sign = np.where(a < c, 1.0, -1.0).astype(np.float32)
                rows.append(row_base[valid])
                cols.append(self.offset_matchup + pair)
                vals.append(sign)

        matrix = sparse.coo_matrix(
            (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
            shape=(n, self.sparse_dim),
            dtype=np.float32,
        ).tocsr()
        matrix.sum_duplicates()
        return matrix

    def dense_features(
        self,
        map_idx: np.ndarray,
        ally: np.ndarray,
        enemy: np.ndarray,
        first_pick_ally: np.ndarray,
        avg_elo: np.ndarray,
    ) -> np.ndarray:
        n = len(map_idx)
        aggregate = self.aggregate_features(map_idx, ally, enemy, first_pick_ally, avg_elo)
        out = np.zeros((n, self.dense_dim), dtype=np.float32)
        out[:, : self.aggregate_dim] = aggregate
        out[np.arange(n), self.offset_map + map_idx] = 1.0
        for slot in range(3):
            valid = ally[:, slot] >= 0
            out[np.arange(n)[valid], self.offset_brawler + ally[valid, slot]] += 1.0
            valid = enemy[:, slot] >= 0
            out[np.arange(n)[valid], self.offset_brawler + enemy[valid, slot]] -= 1.0
        return out

    def single_state_arrays(
        self,
        map_name: str,
        ally_names: Sequence[str],
        enemy_names: Sequence[str],
        first_pick_ally: bool | None,
        avg_elo: float = 14.66,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        if map_name not in self.map_to_idx:
            raise ValueError(f"Unknown map: {map_name}")
        map_idx = np.array([self.map_to_idx[map_name]], dtype=np.int32)
        ally = np.full((1, 3), -1, dtype=np.int32)
        enemy = np.full((1, 3), -1, dtype=np.int32)
        ally_codes = self.encode_brawlers(ally_names)
        enemy_codes = self.encode_brawlers(enemy_names)
        if len(ally_codes) > 3 or len(enemy_codes) > 3:
            raise ValueError("Each team can contain at most three brawlers")
        ally[0, : len(ally_codes)] = ally_codes
        enemy[0, : len(enemy_codes)] = enemy_codes
        first = np.array([0 if first_pick_ally is None else (1 if first_pick_ally else -1)], dtype=np.float32)
        elo = np.array([avg_elo], dtype=np.float32)
        return map_idx, ally, enemy, first, elo

    def heuristic_probability(
        self,
        map_idx: np.ndarray,
        ally: np.ndarray,
        enemy: np.ndarray,
        first_pick_ally: np.ndarray,
        avg_elo: np.ndarray,
    ) -> np.ndarray:
        """Current PickForge heuristic expressed as an uncalibrated score.

        The returned value is a signed draft-strength difference, not a
        probability.  Training code calibrates it on validation data when
        comparing it with probabilistic models.
        """
        agg = self.aggregate_features(map_idx, ally, enemy, first_pick_ally, avg_elo)
        ally_wr = agg[:, 7]
        enemy_wr = agg[:, 8]
        matchup = agg[:, 13]
        ally_syn = agg[:, 15]
        enemy_syn = agg[:, 16]
        ally_score = 0.50 * ally_wr + 0.35 * matchup + 0.15 * ally_syn
        enemy_score = 0.50 * enemy_wr + 0.35 * (1.0 - matchup) + 0.15 * enemy_syn
        return (ally_score - enemy_score).astype(np.float32)


def load_metadata(path: str | Path) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
