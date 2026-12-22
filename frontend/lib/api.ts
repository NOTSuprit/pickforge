import type {
  BanRecommendationResponse,
  BrawlerInfo,
  EvaluateResponse,
  MapInfo,
  ModelMetadata,
  RecommendationResponse,
  Team,
  TierEntry,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const payload = (await response.json()) as { detail?: string };
      detail = payload.detail ?? detail;
    } catch {
      // Keep the HTTP status text.
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export interface DraftPayload {
  map: string;
  ally_picks: string[];
  enemy_picks: string[];
  bans: string[];
  first_pick_team: Team;
  current_turn: Team;
  avg_elo?: number;
  limit?: number;
}

export const api = {
  maps: () => request<MapInfo[]>("/api/v1/maps"),
  brawlers: () => request<BrawlerInfo[]>("/api/v1/brawlers"),
  model: () => request<ModelMetadata>("/api/v1/model"),
  tierList: (mapSlug: string) =>
    request<TierEntry[]>(`/api/v1/maps/${encodeURIComponent(mapSlug)}/tier-list`),
  recommend: (payload: DraftPayload) =>
    request<RecommendationResponse>("/api/v1/drafts/recommend", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  evaluate: (payload: DraftPayload) =>
    request<EvaluateResponse>("/api/v1/drafts/evaluate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  banRecommendations: (payload: DraftPayload) =>
    request<BanRecommendationResponse>("/api/v1/drafts/ban-recommendations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
