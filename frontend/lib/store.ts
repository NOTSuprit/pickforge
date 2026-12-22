import { create } from "zustand";
import { currentTurn } from "./draft";
import type { MapInfo, Team } from "./types";

interface Snapshot {
  allyPicks: string[];
  enemyPicks: string[];
  bans: string[];
}

interface DraftState extends Snapshot {
  selectedMap: MapInfo | null;
  firstPickTeam: Team;
  banMode: boolean;
  history: Snapshot[];
  selectMap: (map: MapInfo | null) => void;
  setFirstPickTeam: (team: Team) => void;
  setBanMode: (enabled: boolean) => void;
  pick: (brawler: string) => void;
  toggleBan: (brawler: string) => void;
  undo: () => void;
  resetDraft: () => void;
  hydrate: (state: Partial<DraftState>) => void;
}

function snapshot(state: DraftState): Snapshot {
  return {
    allyPicks: [...state.allyPicks],
    enemyPicks: [...state.enemyPicks],
    bans: [...state.bans],
  };
}

export const useDraftStore = create<DraftState>((set, get) => ({
  selectedMap: null,
  allyPicks: [],
  enemyPicks: [],
  bans: [],
  firstPickTeam: "ally",
  banMode: false,
  history: [],

  selectMap: (map) =>
    set({
      selectedMap: map,
      allyPicks: [],
      enemyPicks: [],
      bans: [],
      history: [],
      banMode: false,
    }),

  setFirstPickTeam: (team) =>
    set({
      firstPickTeam: team,
      allyPicks: [],
      enemyPicks: [],
      bans: [],
      history: [],
    }),

  setBanMode: (enabled) => set({ banMode: enabled }),

  pick: (brawler) => {
    const state = get();
    if (
      state.bans.includes(brawler) ||
      state.allyPicks.includes(brawler) ||
      state.enemyPicks.includes(brawler)
    ) {
      return;
    }
    const turn = currentTurn(state.allyPicks, state.enemyPicks, state.firstPickTeam);
    if (!turn) return;
    set({
      history: [...state.history, snapshot(state)],
      allyPicks: turn === "ally" ? [...state.allyPicks, brawler] : state.allyPicks,
      enemyPicks: turn === "enemy" ? [...state.enemyPicks, brawler] : state.enemyPicks,
    });
  },

  toggleBan: (brawler) => {
    const state = get();
    if (state.allyPicks.includes(brawler) || state.enemyPicks.includes(brawler)) return;
    const alreadyBanned = state.bans.includes(brawler);
    if (!alreadyBanned && state.bans.length >= 6) return;
    set({
      history: [...state.history, snapshot(state)],
      bans: alreadyBanned
        ? state.bans.filter((name) => name !== brawler)
        : [...state.bans, brawler],
    });
  },

  undo: () => {
    const state = get();
    const previous = state.history[state.history.length - 1];
    if (!previous) return;
    set({ ...previous, history: state.history.slice(0, -1) });
  },

  resetDraft: () => set({ allyPicks: [], enemyPicks: [], bans: [], history: [], banMode: false }),

  hydrate: (state) => set(state),
}));
