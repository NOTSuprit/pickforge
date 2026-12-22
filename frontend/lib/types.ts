export type Team = "ally" | "enemy";

export interface MapInfo {
  slug: string;
  name: string;
  mode: string;
  sets: number;
}

export interface BrawlerInfo {
  slug: string;
  name: string;
  image_url?: string | null;
}

export interface Recommendation {
  rank: number;
  brawler: string;
  predicted_win_probability: number;
  probability_delta: number;
  draft_score: number;
  map_win_rate: number;
  pick_rate: number;
  counter_win_rate: number | null;
  synergy_win_rate: number | null;
  sample_picks: number;
  confidence: "high" | "medium" | "low";
  trap_pick: boolean;
  reasons: string[];
}

export interface RecommendationResponse {
  map: string;
  current_turn: Team;
  baseline_win_probability: number;
  recommendations: Recommendation[];
  model_version: string;
  model_type: string;
  data_version: string;
}

export interface EvaluateResponse {
  map: string;
  ally_win_probability: number;
  enemy_win_probability: number;
  heuristic_draft_edge: number;
  model_version: string;
  data_version: string;
}

export interface BanRecommendation {
  rank: number;
  brawler: string;
  ban_score: number;
  map_win_rate: number;
  pick_rate: number;
  opponent_first_pick_win_probability: number;
  reasons: string[];
}

export interface BanRecommendationResponse {
  map: string;
  recommendations: BanRecommendation[];
  model_version: string;
  data_version: string;
}

export interface TierEntry {
  brawler: string;
  picks: number;
  pick_rate: number;
  win_rate: number;
  tier: string;
  trap_pick: boolean;
}

export interface ModelMetadata {
  model_version: string;
  data_version: string;
  selected_model: string;
  clean_sets: number;
  maps: number;
  brawlers: number;
  metrics?: Record<
    string,
    {
      validation?: Record<string, number>;
      test?: Record<string, number>;
    }
  >;
  limitations?: string[];
}
