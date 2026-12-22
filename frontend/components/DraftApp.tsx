"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { api, type DraftPayload } from "@/lib/api";
import { BRAWLER_ASSETS, MAP_ASSETS, MODE_COLORS } from "@/lib/assets";
import { currentTurn, displayName, initials, percent, pickSequence } from "@/lib/draft";
import { useDraftStore } from "@/lib/store";
import type { BrawlerInfo, MapInfo, Team, TierEntry } from "@/lib/types";

const MODE_LABELS: Record<string, string> = {
  bounty: "Bounty",
  brawlBall: "Brawl Ball",
  gemGrab: "Gem Grab",
  heist: "Heist",
  hotZone: "Hot Zone",
  knockout: "Knockout",
};
const MODE_ORDER = ["brawlBall", "gemGrab", "heist", "bounty", "hotZone", "knockout"];

type View = "draft" | "tiers" | "method";

function Portrait({ name }: { name: string }) {
  const asset = BRAWLER_ASSETS[name];
  return (
    <span
      className="pwrap"
      style={{ "--rar": asset?.rarityColor ?? "#8B76D6" } as CSSProperties}
      aria-hidden="true"
    >
      <span className="initials">{initials(name)}</span>
      {asset && (
        // Locally bundled portraits, matching the prototype's real brawler artwork.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={asset.imageUrl}
          alt=""
          loading="lazy"
          draggable={false}
          onError={(event) => {
            event.currentTarget.style.display = "none";
          }}
        />
      )}
    </span>
  );
}

function TeamPanel({
  team,
  picks,
  bans,
  active,
  firstPickTeam,
  totalPicks,
  statsByBrawler,
  onUnban,
}: {
  team: Team;
  picks: string[];
  bans: string[];
  active: boolean;
  firstPickTeam: Team;
  totalPicks: number;
  statsByBrawler: Map<string, TierEntry>;
  onUnban: (brawler: string) => void;
}) {
  const isAlly = team === "ally";
  const sequence = pickSequence(firstPickTeam);
  const seats = sequence
    .map((seatTeam, index) => ({ seatTeam, seat: index + 1 }))
    .filter((item) => item.seatTeam === team);
  const banIndexes = isAlly ? [0, 2, 4] : [1, 3, 5];
  const avg =
    picks.length > 0
      ? picks.reduce((sum, pick) => sum + (statsByBrawler.get(pick)?.win_rate ?? 0), 0) /
        picks.length
      : null;

  return (
    <section className={`team ${isAlly ? "mine" : "enemy"}`} aria-label={isAlly ? "Blue team" : "Red team"}>
      <div className="team-head">
        <span className="team-name">{isAlly ? "Blue Team" : "Red Team"}</span>
        {avg !== null && (
          <span className="team-avg">
            avg map WR <b className="num">{percent(avg)}</b>
          </span>
        )}
      </div>

      <div className="slots">
        {seats.map(({ seat }, slotIndex) => {
          const pick = picks[slotIndex];
          const isCurrent = active && slotIndex === picks.length && totalPicks < 6;
          const stat = pick ? statsByBrawler.get(pick) : undefined;
          return (
            <div
              key={seat}
              className={`slot ${pick ? "filled" : "empty"} ${isCurrent ? "current" : ""}`}
              data-seat-num={seat}
            >
              <span className="seat-badge">Seat {seat}</span>
              {pick ? (
                <>
                  <Portrait name={pick} />
                  <span>
                    <span className="slot-name">{displayName(pick)}</span>
                    <br />
                    <span className="slot-stats num">
                      {stat
                        ? `${percent(stat.win_rate)} map WR · ${percent(stat.pick_rate)} pick`
                        : "Locked in"}
                    </span>
                  </span>
                </>
              ) : (
                <span>
                  <span className="slot-hint">{isCurrent ? "Picking now" : "Empty"}</span>
                  <br />
                  <span className="slot-sub">Seat {seat}</span>
                </span>
              )}
            </div>
          );
        })}
      </div>

      <div className="bans">
        <div className="bans-label">{isAlly ? "Blue bans" : "Red bans"}</div>
        <div className="ban-row">
          {banIndexes.map((banIndex) => {
            const ban = bans[banIndex];
            const asset = ban ? BRAWLER_ASSETS[ban] : undefined;
            return ban ? (
              <button
                key={banIndex}
                className="ban-slot filled pop-in"
                onClick={() => onUnban(ban)}
                aria-label={`Banned: ${displayName(ban)}. Tap to unban.`}
                title="Tap to unban"
              >
                {asset ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={asset.imageUrl} alt="" draggable={false} />
                ) : (
                  <span className="ban-hint">{initials(ban)}</span>
                )}
                <span className="ban-name">{displayName(ban)}</span>
              </button>
            ) : (
              <button key={banIndex} className="ban-slot" disabled aria-label="Empty ban slot">
                <span className="ban-hint">BAN</span>
              </button>
            );
          })}
        </div>
      </div>
    </section>
  );
}

export default function DraftApp() {
  const {
    selectedMap,
    allyPicks,
    enemyPicks,
    bans,
    firstPickTeam,
    banMode,
    selectMap,
    setFirstPickTeam,
    setBanMode,
    pick,
    toggleBan,
    undo,
    resetDraft,
    hydrate,
  } = useDraftStore();

  const [view, setView] = useState<View>("draft");
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("All");
  const [mapModalOpen, setMapModalOpen] = useState(false);
  const hydratedFromUrl = useRef(false);

  const mapsQuery = useQuery({ queryKey: ["maps"], queryFn: api.maps });
  const brawlersQuery = useQuery({ queryKey: ["brawlers"], queryFn: api.brawlers });
  const modelQuery = useQuery({ queryKey: ["model"], queryFn: api.model });

  const turn = currentTurn(allyPicks, enemyPicks, firstPickTeam);
  const totalPicks = allyPicks.length + enemyPicks.length;

  const payload: DraftPayload | null = selectedMap
    ? {
        map: selectedMap.name,
        ally_picks: allyPicks,
        enemy_picks: enemyPicks,
        bans,
        first_pick_team: firstPickTeam,
        current_turn: turn ?? "ally",
        limit: 10,
      }
    : null;

  const recommendationsQuery = useQuery({
    queryKey: ["recommendations", payload],
    queryFn: () => api.recommend(payload as DraftPayload),
    enabled: Boolean(payload && turn),
  });
  const evaluationQuery = useQuery({
    queryKey: ["evaluation", payload],
    queryFn: () => api.evaluate(payload as DraftPayload),
    enabled: Boolean(payload),
  });
  const banQuery = useQuery({
    queryKey: ["ban-recommendations", payload],
    queryFn: () => api.banRecommendations({ ...(payload as DraftPayload), limit: 5 }),
    enabled: Boolean(payload && bans.length < 6 && totalPicks < 6),
  });
  const tierQuery = useQuery({
    queryKey: ["tier-list", selectedMap?.slug],
    queryFn: () => api.tierList(selectedMap?.slug ?? ""),
    enabled: Boolean(selectedMap),
  });

  useEffect(() => {
    if (hydratedFromUrl.current || !mapsQuery.data) return;
    hydratedFromUrl.current = true;
    const params = new URLSearchParams(window.location.search);
    const mapSlug = params.get("map");
    if (!mapSlug) return;
    const map = mapsQuery.data.find((item) => item.slug === mapSlug);
    if (!map) return;
    const parseList = (key: string) =>
      (params.get(key) ?? "")
        .split(",")
        .map((value) => value.trim().toUpperCase())
        .filter(Boolean)
        .slice(0, key === "bans" ? 6 : 3);
    hydrate({
      selectedMap: map,
      allyPicks: parseList("ally"),
      enemyPicks: parseList("enemy"),
      bans: parseList("bans"),
      firstPickTeam: params.get("first") === "enemy" ? "enemy" : "ally",
      history: [],
    });
  }, [mapsQuery.data, hydrate]);

  useEffect(() => {
    if (!hydratedFromUrl.current) return;
    const params = new URLSearchParams();
    if (selectedMap) {
      params.set("map", selectedMap.slug);
      if (allyPicks.length) params.set("ally", allyPicks.join(","));
      if (enemyPicks.length) params.set("enemy", enemyPicks.join(","));
      if (bans.length) params.set("bans", bans.join(","));
      params.set("first", firstPickTeam);
    }
    const query = params.toString();
    window.history.replaceState(null, "", query ? `?${query}` : window.location.pathname);
  }, [selectedMap, allyPicks, enemyPicks, bans, firstPickTeam]);

  useEffect(() => {
    document.body.classList.toggle("modal-open", mapModalOpen);
    return () => document.body.classList.remove("modal-open");
  }, [mapModalOpen]);

  const roles = useMemo(() => {
    const values = new Set<string>();
    for (const brawler of brawlersQuery.data ?? []) {
      values.add(BRAWLER_ASSETS[brawler.name]?.className ?? "Unknown");
    }
    return ["All", ...Array.from(values).sort()];
  }, [brawlersQuery.data]);

  const statsByBrawler = useMemo(() => {
    const result = new Map<string, TierEntry>();
    for (const entry of tierQuery.data ?? []) result.set(entry.brawler, entry);
    return result;
  }, [tierQuery.data]);

  const filteredBrawlers = useMemo(() => {
    const query = search.trim().toLowerCase();
    return (brawlersQuery.data ?? [])
      .filter((brawler) => {
        const role = BRAWLER_ASSETS[brawler.name]?.className ?? "Unknown";
        return (
          (!query || brawler.name.toLowerCase().includes(query)) &&
          (roleFilter === "All" || role === roleFilter)
        );
      })
      .sort((a, b) => {
        const aStat = statsByBrawler.get(a.name);
        const bStat = statsByBrawler.get(b.name);
        return (bStat?.win_rate ?? 0) - (aStat?.win_rate ?? 0);
      });
  }, [brawlersQuery.data, roleFilter, search, statsByBrawler]);

  const recommendationByBrawler = useMemo(() => {
    const result = new Map<string, number>();
    for (const rec of recommendationsQuery.data?.recommendations ?? []) {
      result.set(rec.brawler, rec.rank);
    }
    return result;
  }, [recommendationsQuery.data]);

  const apiError = mapsQuery.error ?? brawlersQuery.error ?? recommendationsQuery.error;
  const selectedModelMetrics = modelQuery.data?.selected_model
    ? modelQuery.data.metrics?.[modelQuery.data.selected_model]
    : undefined;
  const selectedMapAsset = selectedMap ? MAP_ASSETS[selectedMap.name] : undefined;
  const topRecommendation = recommendationsQuery.data?.recommendations[0];

  function handleBrawlerClick(brawler: BrawlerInfo) {
    if (banMode) toggleBan(brawler.name);
    else pick(brawler.name);
  }

  function chooseMap(map: MapInfo | null) {
    selectMap(map);
    setSearch("");
    setRoleFilter("All");
    setMapModalOpen(false);
    setView("draft");
  }

  return (
    <>
      <header className="topbar">
        <div className="topbar-in">
          <div className="brand" aria-label="PickForge">
            <span className="brand-mark">★</span>
            <span className="brand-word">
              PICK<em>FORGE</em>
            </span>
          </div>
          <nav className="tabs" aria-label="PickForge views">
            {(
              [
                ["draft", "Draft"],
                ["tiers", "Tier List"],
                ["method", "Methodology"],
              ] as [View, string][]
            ).map(([itemView, label]) => (
              <button
                key={itemView}
                className="tab"
                role="tab"
                aria-selected={view === itemView}
                onClick={() => setView(itemView)}
              >
                {label}
              </button>
            ))}
          </nav>
          <div className="fresh">
            <span className="dot" />
            <span className="fresh-text">
              {modelQuery.data
                ? `ML ensemble · ${modelQuery.data.clean_sets.toLocaleString()} ranked sets`
                : "ML draft assistant"}
            </span>
          </div>
          {selectedMap && (
            <div className="top-actions">
              <button className="btn" onClick={undo}>
                Undo
              </button>
              <button className="btn gold" onClick={resetDraft}>
                Reset draft
              </button>
            </div>
          )}
        </div>
        {selectedMap && topRecommendation && turn && (
          <button className="recbar" onClick={() => pick(topRecommendation.brawler)}>
            <Portrait name={topRecommendation.brawler} />
            <span className="recbar-main">
              <span className="recbar-phase">
                Pick {totalPicks + 1} of 6 · {turn === "ally" ? "Blue team" : "Red team"} · Top ML pick
              </span>
              <span className="recbar-name">{displayName(topRecommendation.brawler)}</span>
            </span>
            <span className="recbar-score">
              {percent(topRecommendation.predicted_win_probability, 0)}
              <small>Win prob.</small>
            </span>
          </button>
        )}
      </header>

      <main className="wrap">
        {apiError && (
          <div className="api-error">
            <strong>Could not reach the PickForge API.</strong> Start the FastAPI backend on port
            8000, then refresh.
            <div>{apiError instanceof Error ? apiError.message : ""}</div>
          </div>
        )}

        {view === "method" ? (
          <section className="prose method-panel">
            <h2>How PickForge works</h2>
            <p>
              Same game-like draft board as the prototype, but now the React frontend sends every
              draft state to FastAPI. The backend evaluates every legal brawler with a trained
              win-probability model and ranks the next pick by predicted win probability.
            </p>
            <div className="method-grid">
              <div className="method-card">
                <b>{modelQuery.data?.selected_model ?? "ML ensemble"}</b>
                <span>Selected model</span>
              </div>
              <div className="method-card">
                <b>{modelQuery.data?.clean_sets.toLocaleString() ?? "2,926,036"}</b>
                <span>Clean ranked sets</span>
              </div>
              <div className="method-card">
                <b>{selectedModelMetrics?.test?.log_loss?.toFixed(4) ?? "0.6729"}</b>
                <span>Temporal test log loss</span>
              </div>
              <div className="method-card">
                <b>
                  {selectedModelMetrics?.test?.accuracy
                    ? percent(selectedModelMetrics.test.accuracy)
                    : "57.7%"}
                </b>
                <span>Temporal test accuracy</span>
              </div>
            </div>
            <h3>Model</h3>
            <div className="formula">
              P(team eventually wins | map, partial picks, first-pick team, elo)
            </div>
            <p>
              The serving model is an equal-weight ensemble of sparse logistic regression and
              histogram gradient boosting. It uses map strength, counter matchups, synergy pairs,
              brawler identity, map × brawler identity and draft-stage features.
            </p>
            <h3>Honest limits</h3>
            <ul>
              {(modelQuery.data?.limitations ?? []).map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p>
              Brawler portraits and map layouts are bundled locally from BrawlAPI / Brawlify. Match data comes
              from the EliF77/brawlstars-ranked season-57 dataset.
            </p>
          </section>
        ) : view === "tiers" ? (
          !selectedMap ? (
            <section className="tier-prompt">
              <h2>Pick a map first</h2>
              <p>Tier lists are map-specific, so select the ranked map on the draft screen first.</p>
              <button className="btn" onClick={() => setView("draft")}>
                Go to draft
              </button>
            </section>
          ) : (
            <section className="tier-section">
              <h2>{selectedMap.name} tier list</h2>
              <p className="grid-hint">
                {MODE_LABELS[selectedMap.mode] ?? selectedMap.mode} ·{" "}
                {selectedMap.sets.toLocaleString()} ranked sets · smoothed map win rate
              </p>
              {tierQuery.isLoading ? (
                <div className="loading-card">Loading tiers…</div>
              ) : (
                ["S", "A", "B", "C", "D"].map((tier) => {
                  const entries = (tierQuery.data ?? []).filter((entry) => entry.tier === tier);
                  if (!entries.length) return null;
                  return (
                    <div className="tier-row" key={tier}>
                      <div className={`tier-letter tier-${tier}`}>{tier}</div>
                      <div className="tier-tiles">
                        {entries.map((entry) => (
                          <div
                            className="tier-tile"
                            key={entry.brawler}
                            style={
                              {
                                "--rar":
                                  BRAWLER_ASSETS[entry.brawler]?.rarityColor ?? "#8B76D6",
                              } as CSSProperties
                            }
                            title={`${displayName(entry.brawler)}: ${percent(entry.win_rate)} map WR, ${percent(entry.pick_rate)} pick rate`}
                          >
                            <Portrait name={entry.brawler} />
                            <div className="tt-name">{displayName(entry.brawler)}</div>
                            <div className="tt-stats num">
                              {percent(entry.win_rate)} · {percent(entry.pick_rate)} pick
                            </div>
                            {entry.trap_pick && <span className="tile-trap">!</span>}
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })
              )}
            </section>
          )
        ) : (
          <>
            <section className="controls" aria-label="Draft controls">
              <div className="ctl map-ctl">
                <label className="ctl-label" htmlFor="map-select">Map</label>
                <select
                  id="map-select"
                  className="map-select"
                  value={selectedMap?.slug ?? ""}
                  onChange={(event) =>
                    chooseMap(
                      mapsQuery.data?.find((map) => map.slug === event.target.value) ?? null,
                    )
                  }
                >
                  <option value="">Select map</option>
                  {MODE_ORDER.map((mode) => (
                    <optgroup key={mode} label={MODE_LABELS[mode]}>
                      {(mapsQuery.data ?? [])
                        .filter((map) => map.mode === mode)
                        .map((map) => (
                          <option key={map.slug} value={map.slug}>
                            {map.name} · {map.sets.toLocaleString()} sets
                          </option>
                        ))}
                    </optgroup>
                  ))}
                </select>
                <span className="map-sub">
                  {selectedMap
                    ? `${MODE_LABELS[selectedMap.mode] ?? selectedMap.mode} · ${selectedMap.sets.toLocaleString()} ranked sets`
                    : "Choose a map to start drafting"}
                </span>
              </div>

              <div className="ctl">
                <span className="ctl-label">Who starts?</span>
                <div className="seg" role="group" aria-label="Which team starts">
                  <button
                    className="start-blue"
                    aria-pressed={firstPickTeam === "ally"}
                    onClick={() => setFirstPickTeam("ally")}
                  >
                    Blue team
                  </button>
                  <button
                    className="start-red"
                    aria-pressed={firstPickTeam === "enemy"}
                    onClick={() => setFirstPickTeam("enemy")}
                  >
                    Red team
                  </button>
                </div>
              </div>

              <div className="ctl reset-ctl">
                <span className="ctl-label">Draft</span>
                <button className="btn gold reset-btn" onClick={resetDraft}>
                  Reset draft
                </button>
                <span className="map-sub">Clears picks & bans, keeps map</span>
              </div>

              <div className="ctl">
                <span className="ctl-label">Ban mode</span>
                <div className="switch-row">
                  <button
                    className="switch"
                    role="switch"
                    aria-checked={banMode}
                    aria-label="Ban mode"
                    onClick={() => setBanMode(!banMode)}
                  />
                  <span>
                    <span className="switch-label">{banMode ? "Banning" : "Picking"}</span>
                    <br />
                    <span className="switch-hint">right-click also bans</span>
                  </span>
                </div>
              </div>
            </section>

            <div className="arena">
              <TeamPanel
                team="ally"
                picks={allyPicks}
                bans={bans}
                active={turn === "ally"}
                firstPickTeam={firstPickTeam}
                totalPicks={totalPicks}
                statsByBrawler={statsByBrawler}
                onUnban={toggleBan}
              />

              <div className="centre">
                {!selectedMap ? (
                  <section className="map-banner map-empty">
                    <div className="map-empty-inner">
                      <span className="mode-chip">Ranked draft</span>
                      <h2>Select a map above</h2>
                      <p>Then choose whether Blue team or Red team starts. No extra map page.</p>
                      <button className="btn gold" onClick={resetDraft}>
                        Reset draft
                      </button>
                    </div>
                  </section>
                ) : (
                  <>
                <section
                  className="map-banner"
                  style={
                    {
                      "--mode-color":
                        selectedMapAsset?.modeColor ?? MODE_COLORS[selectedMap.mode] ?? "#FFC400",
                    } as CSSProperties
                  }
                >
                  <div className="map-banner-top">
                    <button
                      className="map-figure"
                      onClick={() => setMapModalOpen(true)}
                      aria-label={`Enlarge ${selectedMap.name} map layout`}
                    >
                      {selectedMapAsset ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={selectedMapAsset.imageUrl} alt="" draggable={false} />
                      ) : (
                        <span className="map-fallback">{selectedMap.name}</span>
                      )}
                      <span className="zoom-badge">⤢ Enlarge</span>
                    </button>
                    <div className="map-head">
                      <div className="map-banner-row">
                        <span className="mode-chip">
                          {MODE_LABELS[selectedMap.mode] ?? selectedMap.mode}
                        </span>
                        <span className="map-title">{selectedMap.name}</span>
                        <span className="map-meta num">
                          {selectedMap.sets.toLocaleString()} ranked sets
                        </span>
                        <span className="phase-pill" role="status">
                          {banMode
                            ? `Ban mode · ${bans.length} of 6`
                            : turn
                              ? `Pick ${totalPicks + 1} of 6 · ${turn === "ally" ? "Blue team" : "Red team"}`
                              : "Draft complete"}
                        </span>
                      </div>
                      <div className="phase-actions">
                        <button className="btn" onClick={undo}>
                          Undo
                        </button>
                        <button className="btn gold" onClick={resetDraft}>
                          Reset draft
                        </button>
                      </div>
                    </div>
                  </div>

                  {evaluationQuery.data && (
                    <div className="edge" aria-label="Model win probability">
                      <div className="edge-labels">
                        <span className="e-mine">
                          Blue team <span className="num">{percent(evaluationQuery.data.ally_win_probability)}</span>
                        </span>
                        <span>ML win probability</span>
                        <span className="e-enemy">
                          Red team <span className="num">{percent(evaluationQuery.data.enemy_win_probability)}</span>
                        </span>
                      </div>
                      <div className="edge-bar">
                        <div
                          className="edge-fill"
                          style={{ width: `${evaluationQuery.data.ally_win_probability * 100}%` }}
                        />
                      </div>
                      <div className="edge-note">
                        Ensemble model estimate from the current partial draft
                      </div>
                    </div>
                  )}
                </section>

                {turn ? (
                  <>
                    <div className="rec-head">
                      <span className="rec-head-title">
                        {banMode ? "Ban suggestions" : `Top ${turn === "ally" ? "blue" : "red"} picks`}
                      </span>
                      <span className="rec-head-sub">
                        {banMode
                          ? "Tap a brawler below to ban or unban"
                          : "Ranked by ML win probability · tap to lock"}
                      </span>
                    </div>
                    {recommendationsQuery.isLoading ? (
                      <div className="loading-card">Running model…</div>
                    ) : (
                      <div className="ranks" aria-label="Top 5 recommendations">
                        {(recommendationsQuery.data?.recommendations ?? [])
                          .slice(0, 5)
                          .map((rec) => {
                            const asset = BRAWLER_ASSETS[rec.brawler];
                            return (
                              <button
                                key={rec.brawler}
                                className={`rank-row ${rec.rank === 1 ? "is-top" : ""}`}
                                onClick={() => (banMode ? toggleBan(rec.brawler) : pick(rec.brawler))}
                              >
                                <span className="rank-num">#{rec.rank}</span>
                                <Portrait name={rec.brawler} />
                                <span className="rank-main">
                                  <span className="rank-name">
                                    <span className="rank-bname">{displayName(rec.brawler)}</span>
                                    {asset && <span className="rank-class">{asset.className}</span>}
                                    {asset && (
                                      <span
                                        className="rarity"
                                        style={{ color: asset.rarityColor }}
                                      >
                                        {asset.rarity}
                                      </span>
                                    )}
                                    {rec.trap_pick && (
                                      <span className="trap-badge">Popular but losing</span>
                                    )}
                                  </span>
                                  <span className="rank-reason">
                                    {rec.reasons[1] ?? rec.reasons[0]}
                                  </span>
                                  <span className="rank-stats num">
                                    <span className="rstat">
                                      <span className="lbl-full">Draft</span>
                                      <span className="lbl-short">D</span>{" "}
                                      <b>{percent(rec.draft_score, 0)}</b>
                                    </span>
                                    <span className={`rstat ${rec.map_win_rate >= 0.53 ? "good" : rec.map_win_rate < 0.47 ? "warn" : ""}`}>
                                      <span className="lbl-full">Map</span>
                                      <span className="lbl-short">M</span>{" "}
                                      <b>{percent(rec.map_win_rate, 0)}</b>
                                    </span>
                                    {rec.counter_win_rate !== null && (
                                      <span className={`rstat ${rec.counter_win_rate >= 0.53 ? "good" : rec.counter_win_rate < 0.47 ? "warn" : ""}`}>
                                        <span className="lbl-full">Counter</span>
                                        <span className="lbl-short">C</span>{" "}
                                        <b>{percent(rec.counter_win_rate, 0)}</b>
                                      </span>
                                    )}
                                    {rec.synergy_win_rate !== null && (
                                      <span className={`rstat ${rec.synergy_win_rate >= 0.53 ? "good" : rec.synergy_win_rate < 0.47 ? "warn" : ""}`}>
                                        <span className="lbl-full">Synergy</span>
                                        <span className="lbl-short">S</span>{" "}
                                        <b>{percent(rec.synergy_win_rate, 0)}</b>
                                      </span>
                                    )}
                                    <span className="rstat conf">
                                      {rec.probability_delta >= 0 ? "+" : ""}
                                      {(rec.probability_delta * 100).toFixed(1)} pts
                                    </span>
                                  </span>
                                </span>
                                <span className="rank-score num">
                                  {percent(rec.predicted_win_probability, 0)}
                                  <small>Win prob.</small>
                                </span>
                              </button>
                            );
                          })}
                      </div>
                    )}

                    {banQuery.data && (
                      <section className="ban-suggestions">
                        <h3>Suggested bans</h3>
                        <div className="ban-chip-row">
                          {banQuery.data.recommendations.map((ban) => (
                            <button
                              key={ban.brawler}
                              className="ban-chip"
                              onClick={() => toggleBan(ban.brawler)}
                              title={ban.reasons.join(" · ")}
                            >
                              <Portrait name={ban.brawler} />
                              #{ban.rank} {displayName(ban.brawler)} · {percent(ban.map_win_rate)}
                            </button>
                          ))}
                        </div>
                      </section>
                    )}
                  </>
                ) : (
                  <section className="done-card">
                    <h2>Draft locked!</h2>
                    <p>
                      Final ML estimate: Blue team{" "}
                      {evaluationQuery.data
                        ? percent(evaluationQuery.data.ally_win_probability)
                        : "—"}{" "}
                      vs Red team{" "}
                      {evaluationQuery.data
                        ? percent(evaluationQuery.data.enemy_win_probability)
                        : "—"}
                      .
                    </p>
                    <button className="btn gold" onClick={resetDraft}>
                      Start another draft
                    </button>
                  </section>
                )}
                  </>
                )}
              </div>

              <TeamPanel
                team="enemy"
                picks={enemyPicks}
                bans={bans}
                active={turn === "enemy"}
                firstPickTeam={firstPickTeam}
                totalPicks={totalPicks}
                statsByBrawler={statsByBrawler}
                onUnban={toggleBan}
              />
            </div>

            {!selectedMap ? (
              <section className="grid-section grid-empty">
                <span className="grid-title">Select a map to see brawlers and ML rankings</span>
              </section>
            ) : (
            <section className="grid-section" aria-label="All brawlers">
              <div className="grid-head">
                <span className="grid-title">
                  {banMode
                    ? "Tap a brawler to ban / unban"
                    : turn
                      ? `Tap a brawler to lock ${turn === "ally" ? "blue" : "red"} pick`
                      : "Draft complete"}
                </span>
                <span className="grid-hint">
                  Left-click pick · Right-click ban · Sorted by map win rate ·{" "}
                  <span className="wr-good" style={{ fontWeight: 800 }}>green ≥53%</span> ·{" "}
                  <span className="wr-bad" style={{ fontWeight: 800 }}>red &lt;47%</span> · ⚠ =
                  popular but losing
                  {banMode && <span className="ban-mode-note"> · BAN MODE ON</span>}
                </span>
                <div className="search-box">
                  <span className="s-icon" aria-hidden="true">⌕</span>
                  <input
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Search brawlers…"
                    aria-label="Search brawlers"
                  />
                </div>
              </div>

              <div className="role-chips" role="group" aria-label="Filter by class">
                {roles.map((role) => (
                  <button
                    key={role}
                    className="role-chip"
                    aria-pressed={roleFilter === role}
                    onClick={() => setRoleFilter(role)}
                  >
                    {role}
                  </button>
                ))}
              </div>

              <div className="bgrid">
                {filteredBrawlers.map((brawler) => {
                  const pickedTeam = allyPicks.includes(brawler.name)
                    ? "mine"
                    : enemyPicks.includes(brawler.name)
                      ? "enemy"
                      : null;
                  const banned = bans.includes(brawler.name);
                  const rank = recommendationByBrawler.get(brawler.name);
                  const stat = statsByBrawler.get(brawler.name);
                  const asset = BRAWLER_ASSETS[brawler.name];
                  return (
                    <button
                      key={brawler.slug}
                      className={`tile ${pickedTeam ? `picked-${pickedTeam} unavailable` : ""} ${banned ? "is-banned unavailable" : ""}`}
                      style={{ "--rar": asset?.rarityColor ?? "#8B76D6" } as CSSProperties}
                      disabled={Boolean(pickedTeam) || (!banned && !turn && !banMode)}
                      onClick={() => handleBrawlerClick(brawler)}
                      onContextMenu={(event) => {
                        event.preventDefault();
                        toggleBan(brawler.name);
                      }}
                      aria-label={`${displayName(brawler.name)}${stat ? `, ${percent(stat.win_rate)} win rate on ${selectedMap?.name ?? "selected map"}` : ""}${banned ? ", banned" : pickedTeam ? ", picked" : ""}`}
                    >
                      {rank && rank <= 5 && !pickedTeam && !banned && (
                        <span className="tile-rank">#{rank}</span>
                      )}
                      {stat?.trap_pick && <span className="tile-trap">⚠</span>}
                      <Portrait name={brawler.name} />
                      <span className="tile-name">{displayName(brawler.name)}</span>
                      <span className="tile-stats num">
                        {stat ? (
                          <>
                            <span
                              className={
                                stat.win_rate >= 0.53
                                  ? "wr-good"
                                  : stat.win_rate < 0.47
                                    ? "wr-bad"
                                    : "wr-mid"
                              }
                            >
                              {percent(stat.win_rate)}
                            </span>{" "}
                            · {percent(stat.pick_rate)} pick
                          </>
                        ) : (
                          asset?.className ?? "Brawler"
                        )}
                      </span>
                      {pickedTeam && (
                        <span className="picked-tag">
                          {pickedTeam === "mine" ? "Blue team" : "Red team"}
                        </span>
                      )}
                    </button>
                  );
                })}
                {filteredBrawlers.length === 0 && (
                  <div className="no-results">No brawlers match that search.</div>
                )}
              </div>
            </section>
            )}

            <div className="bottom-bar">
              <button className="btn" onClick={undo}>
                Undo
              </button>
              <button className="btn" id="modeBtn" onClick={() => setBanMode(!banMode)}>
                {banMode ? "Pick mode" : "Ban mode"}
              </button>
              <button className="btn" onClick={resetDraft}>
                Reset
              </button>
            </div>
          </>
        )}

        <footer className="footer-note">
          Unofficial fan tool. Not affiliated with, endorsed, or sponsored by Supercell.
          <br />
          Portraits and map layouts bundled locally from BrawlAPI / Brawlify.
        </footer>
      </main>

      {mapModalOpen && selectedMap && selectedMapAsset && (
        <div
          className="map-modal"
          role="dialog"
          aria-modal="true"
          aria-label={`${selectedMap.name} map layout`}
          onClick={() => setMapModalOpen(false)}
        >
          <div className="map-modal-card" onClick={(event) => event.stopPropagation()}>
            <div className="map-modal-head">
              <span
                className="mode-chip"
                style={{ background: selectedMapAsset.modeColor, color: "#0E0724" }}
              >
                {MODE_LABELS[selectedMap.mode] ?? selectedMap.mode}
              </span>
              <span className="map-modal-title">{selectedMap.name}</span>
              <button className="btn map-modal-close" onClick={() => setMapModalOpen(false)}>
                Close
              </button>
            </div>
            <div className="map-modal-imgwrap">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={selectedMapAsset.imageUrl}
                alt={`${selectedMap.name} map layout, enlarged`}
                draggable={false}
              />
            </div>
            <div className="map-modal-note">
              Check lanes, walls and bushes before locking the draft.
            </div>
          </div>
        </div>
      )}
    </>
  );
}
