import type { Team } from "./types";

export function pickSequence(firstPickTeam: Team): Team[] {
  return firstPickTeam === "ally"
    ? ["ally", "enemy", "enemy", "ally", "ally", "enemy"]
    : ["enemy", "ally", "ally", "enemy", "enemy", "ally"];
}

export function currentTurn(
  allyPicks: string[],
  enemyPicks: string[],
  firstPickTeam: Team,
): Team | null {
  const total = allyPicks.length + enemyPicks.length;
  if (total >= 6) return null;
  return pickSequence(firstPickTeam)[total];
}

export function initials(name: string): string {
  const clean = name.replace(/[^A-Z0-9 ]/gi, " ").trim();
  const parts = clean.split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
}

export function displayName(name: string): string {
  return name
    .toLowerCase()
    .split(" ")
    .map((part) => {
      if (part === "mr.") return "Mr.";
      if (part === "&") return "&";
      return part.charAt(0).toUpperCase() + part.slice(1);
    })
    .join(" ");
}

export function percent(value: number, digits = 1): string {
  return `${(value * 100).toFixed(digits)}%`;
}
