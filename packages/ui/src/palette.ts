// Generated from the colour research (.impeccable/research) by the design build: do not edit by hand.
// Countries: researched flag colours, calmed in OKLCH and contrast-checked (WCAG 4.5:1 text, 3:1 shapes).
// Teams: broadcast/livery colours (approximations), same rules. Unknown subjects fall back to the neutral tape.
export type SubjectTheme = { rail: string; railText: string; highlight: string; highlightText: string; edge: string; card: string; ink: string; stripe: string[] };
export type TeamTheme = SubjectTheme & { name: string };
export const NEUTRAL: SubjectTheme = {"rail": "#1f3a93", "railText": "#f3f1ec", "highlight": "#c8102e", "highlightText": "#ffffff", "edge": "#f3f1ec", "card": "#1b2a52", "ink": "#1f3a93", "stripe": ["#c8102e", "#1f3a93"]};
export const COUNTRIES: Record<string, SubjectTheme> = {
 "Australia": {
  "rail": "#2a633a",
  "railText": "#f3f1ec",
  "highlight": "#e2be51",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#0c371a",
  "ink": "#163c21",
  "stripe": [
   "#2f4676",
   "#ecebe6",
   "#be5a55"
  ]
 },
 "Austria": {
  "rail": "#8f3033",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#4b1d1d",
  "ink": "#4f2423",
  "stripe": [
   "#b04e4e",
   "#ecebe6"
  ]
 },
 "Azerbaijan": {
  "rail": "#80cae6",
  "railText": "#2a2b30",
  "highlight": "#d25c5a",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#003343",
  "ink": "#003949",
  "stripe": [
   "#5fa9c4",
   "#c96460",
   "#689658",
   "#ecebe6"
  ]
 },
 "Bahrain": {
  "rail": "#8f3126",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#4b1e18",
  "ink": "#4f251f",
  "stripe": [
   "#bc5a4c",
   "#ecebe6"
  ]
 },
 "Belgium": {
  "rail": "#dcc871",
  "railText": "#2a2b30",
  "highlight": "#34363b",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#372d00",
  "ink": "#3c3201",
  "stripe": [
   "#34363b",
   "#dcc871",
   "#c96460"
  ]
 },
 "Brazil": {
  "rail": "#236435",
  "railText": "#f3f1ec",
  "highlight": "#e2bd50",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#0d3719",
  "ink": "#173c20",
  "stripe": [
   "#4e8e5c",
   "#dcbe6a",
   "#404278",
   "#ecebe6"
  ]
 },
 "Canada": {
  "rail": "#8f3030",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#4b1d1c",
  "ink": "#4f2422",
  "stripe": [
   "#c96460",
   "#ecebe6"
  ]
 },
 "China": {
  "rail": "#8f312b",
  "railText": "#f3f1ec",
  "highlight": "#d1d251",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#4b1e1a",
  "ink": "#4f2420",
  "stripe": [
   "#c46057",
   "#d0d267"
  ]
 },
 "France": {
  "rail": "#23428b",
  "railText": "#f3f1ec",
  "highlight": "#c45146",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#1c2c51",
  "ink": "#223254",
  "stripe": [
   "#23428b",
   "#ecebe6",
   "#bc594e"
  ]
 },
 "Germany": {
  "rail": "#34363b",
  "railText": "#f3f1ec",
  "highlight": "#e2bf51",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#34363b",
  "ink": "#26282d",
  "stripe": [
   "#34363b",
   "#b9574a",
   "#ddc06b"
  ]
 },
 "Hungary": {
  "rail": "#455c49",
  "railText": "#f3f1ec",
  "highlight": "#bf4c4e",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#1e3422",
  "ink": "#173c20",
  "stripe": [
   "#b55655",
   "#ecebe6",
   "#5b735f"
  ]
 },
 "India": {
  "rail": "#ffa37f",
  "railText": "#2a2b30",
  "highlight": "#36704a",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#4a200e",
  "ink": "#4e2616",
  "stripe": [
   "#d87d59",
   "#ecebe6",
   "#406e4f",
   "#274289"
  ]
 },
 "Italy": {
  "rail": "#27633b",
  "railText": "#f3f1ec",
  "highlight": "#bd4a45",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#0a371b",
  "ink": "#143c22",
  "stripe": [
   "#4c885d",
   "#ecebe6",
   "#b4534e"
  ]
 },
 "Japan": {
  "rail": "#ecebe6",
  "railText": "#2a2b30",
  "highlight": "#a93b34",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#34363b",
  "ink": "#26282d",
  "stripe": [
   "#ecebe6",
   "#9f463e"
  ]
 },
 "Korea": {
  "rail": "#ecebe6",
  "railText": "#2a2b30",
  "highlight": "#2c589a",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#34363b",
  "ink": "#26282d",
  "stripe": [
   "#ecebe6",
   "#b45856",
   "#35598f",
   "#34363b"
  ]
 },
 "Malaysia": {
  "rail": "#2c457d",
  "railText": "#f3f1ec",
  "highlight": "#e2bd50",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#1c2c51",
  "ink": "#223254",
  "stripe": [
   "#b14f43",
   "#ecebe6",
   "#2c457d",
   "#dcbf6a"
  ]
 },
 "Mexico": {
  "rail": "#33604b",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#053724",
  "ink": "#073d29",
  "stripe": [
   "#3f6c57",
   "#ecebe6",
   "#b4514c"
  ]
 },
 "Monaco": {
  "rail": "#90302e",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#4b1e1b",
  "ink": "#4f2422",
  "stripe": [
   "#b4514c",
   "#ecebe6"
  ]
 },
 "Netherlands": {
  "rail": "#f9a876",
  "railText": "#2a2b30",
  "highlight": "#375685",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#482206",
  "ink": "#4c2810",
  "stripe": [
   "#9d4b46",
   "#ecebe6",
   "#3d567d"
  ]
 },
 "Portugal": {
  "rail": "#336231",
  "railText": "#f3f1ec",
  "highlight": "#d35f50",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#153614",
  "ink": "#1d3b1c",
  "stripe": [
   "#ca6659",
   "#3c6b39",
   "#d0d267",
   "#ecebe6"
  ]
 },
 "Qatar": {
  "rail": "#803d49",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#4a1d25",
  "ink": "#4e232b",
  "stripe": [
   "#84404c",
   "#ecebe6"
  ]
 },
 "Russia": {
  "rail": "#2c4d8d",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#1a2d51",
  "ink": "#203254",
  "stripe": [
   "#ecebe6",
   "#2c4d8d",
   "#bc5a4c"
  ]
 },
 "Saudi Arabia": {
  "rail": "#375d46",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#103621",
  "ink": "#0f3c25",
  "stripe": [
   "#375d46",
   "#ecebe6"
  ]
 },
 "Singapore": {
  "rail": "#90302f",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#4b1d1c",
  "ink": "#4f2422",
  "stripe": [
   "#c6615c",
   "#ecebe6"
  ]
 },
 "Spain": {
  "rail": "#ddb96b",
  "railText": "#2a2b30",
  "highlight": "#a63f38",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#3c2b00",
  "ink": "#423001",
  "stripe": [
   "#d8b466",
   "#9d4941"
  ]
 },
 "Turkey": {
  "rail": "#8f312a",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#4b1e19",
  "ink": "#4f2420",
  "stripe": [
   "#bd5a50",
   "#ecebe6"
  ]
 },
 "UAE": {
  "rail": "#2a633a",
  "railText": "#f3f1ec",
  "highlight": "#b94548",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#0c371a",
  "ink": "#163c21",
  "stripe": [
   "#b04e4e",
   "#498257",
   "#ecebe6",
   "#34363b"
  ]
 },
 "UK": {
  "rail": "#2f4773",
  "railText": "#f3f1ec",
  "highlight": "#b94548",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#192d51",
  "ink": "#203254",
  "stripe": [
   "#2f4773",
   "#ecebe6",
   "#b04e4e"
  ]
 },
 "USA": {
  "rail": "#31486d",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#182d50",
  "ink": "#1e3354",
  "stripe": [
   "#aa4b4e",
   "#ecebe6",
   "#31486d"
  ]
 }
};
const COUNTRY_ALIAS: Record<string, string> = {"United States": "USA", "United Kingdom": "UK", "Great Britain": "UK", "United Arab Emirates": "UAE", "South Korea": "Korea"};
export const TEAMS: Record<string, TeamTheme> = {
 "red_bull": {
  "name": "Red Bull",
  "stripe": [
   "#3c4761",
   "#ba565c",
   "#dcbc6a"
  ],
  "rail": "#3c4761",
  "railText": "#f3f1ec",
  "highlight": "#c24d57",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#232d45",
  "ink": "#243154"
 },
 "ferrari": {
  "name": "Ferrari",
  "stripe": [
   "#b9574a",
   "#d9ce6c",
   "#34363b"
  ],
  "rail": "#8f3127",
  "railText": "#f3f1ec",
  "highlight": "#dcce4f",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#4b1e18",
  "ink": "#4f251f"
 },
 "mercedes": {
  "name": "Mercedes",
  "stripe": [
   "#34363b",
   "#68bdb0",
   "#34363b"
  ],
  "rail": "#34363b",
  "railText": "#f3f1ec",
  "highlight": "#52c1b1",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#34363b",
  "ink": "#26282d"
 },
 "mclaren": {
  "name": "McLaren",
  "stripe": [
   "#d98b59",
   "#34363b",
   "#ecebe6"
  ],
  "rail": "#f9a876",
  "railText": "#2a2b30",
  "highlight": "#34363b",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#482206",
  "ink": "#4c2810"
 },
 "williams": {
  "name": "Williams",
  "stripe": [
   "#4972c0",
   "#589abf",
   "#ecebe6"
  ],
  "rail": "#2b519c",
  "railText": "#f3f1ec",
  "highlight": "#469bc9",
  "highlightText": "#141518",
  "edge": "#f3f1ec",
  "card": "#1a2d51",
  "ink": "#203254"
 },
 "alpine": {
  "name": "Alpine",
  "stripe": [
   "#5290b2",
   "#da90af",
   "#ecebe6"
  ],
  "rail": "#88c7eb",
  "railText": "#2a2b30",
  "highlight": "#e38ab0",
  "highlightText": "#2a2b30",
  "edge": "#2a2b30",
  "card": "#003249",
  "ink": "#03384f"
 },
 "renault": {
  "name": "Renault",
  "stripe": [
   "#d4d069",
   "#34363b",
   "#ecebe6"
  ],
  "rail": "#d4d069",
  "railText": "#2a2b30",
  "highlight": "#34363b",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#323000",
  "ink": "#373504"
 },
 "lotus_f1": {
  "name": "Lotus",
  "stripe": [
   "#34363b",
   "#a78952",
   "#ecebe6"
  ],
  "rail": "#34363b",
  "railText": "#f3f1ec",
  "highlight": "#ac8741",
  "highlightText": "#141518",
  "edge": "#f3f1ec",
  "card": "#34363b",
  "ink": "#26282d"
 },
 "force_india": {
  "name": "Force India",
  "stripe": [
   "#d499b7",
   "#34363b",
   "#ecebe6"
  ],
  "rail": "#e5a9c7",
  "railText": "#2a2b30",
  "highlight": "#34363b",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#461d34",
  "ink": "#4a2439"
 },
 "racing_point": {
  "name": "Racing Point",
  "stripe": [
   "#d499b7",
   "#34363b",
   "#ecebe6"
  ],
  "rail": "#e5a9c7",
  "railText": "#2a2b30",
  "highlight": "#34363b",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#461d34",
  "ink": "#4a2439"
 },
 "aston_martin": {
  "name": "Aston Martin",
  "stripe": [
   "#3f6b66",
   "#bdc869",
   "#ecebe6"
  ],
  "rail": "#325e5a",
  "railText": "#f3f1ec",
  "highlight": "#bdc950",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#043632",
  "ink": "#003c38"
 },
 "sauber": {
  "name": "Sauber",
  "stripe": [
   "#7fc87b",
   "#34363b",
   "#ecebe6"
  ],
  "rail": "#8ad386",
  "railText": "#2a2b30",
  "highlight": "#34363b",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#153614",
  "ink": "#1d3b1c"
 },
 "alfa": {
  "name": "Alfa Romeo",
  "stripe": [
   "#883d33",
   "#ecebe6",
   "#34363b"
  ],
  "rail": "#863b31",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#4b1e18",
  "ink": "#4f251f"
 },
 "haas": {
  "name": "Haas",
  "stripe": [
   "#ecebe6",
   "#bf5a57",
   "#34363b"
  ],
  "rail": "#ecebe6",
  "railText": "#2a2b30",
  "highlight": "#c75250",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#34363b",
  "ink": "#26282d"
 },
 "toro_rosso": {
  "name": "Toro Rosso",
  "stripe": [
   "#3a4767",
   "#b04e4e",
   "#ecebe6"
  ],
  "rail": "#3a4767",
  "railText": "#f3f1ec",
  "highlight": "#b94548",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#212c4a",
  "ink": "#243154"
 },
 "alphatauri": {
  "name": "AlphaTauri",
  "stripe": [
   "#3b4a56",
   "#ecebe6",
   "#b04e4e"
  ],
  "rail": "#3b4a56",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#34363b",
  "ink": "#26282d"
 },
 "rb": {
  "name": "RB",
  "stripe": [
   "#3856a4",
   "#ecebe6",
   "#bd5a4f"
  ],
  "rail": "#32509d",
  "railText": "#f3f1ec",
  "highlight": "#ecebe6",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#1d2c51",
  "ink": "#233154"
 },
 "marussia": {
  "name": "Marussia",
  "stripe": [
   "#c46057",
   "#34363b",
   "#ecebe6"
  ],
  "rail": "#8f312b",
  "railText": "#f3f1ec",
  "highlight": "#34363b",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#4b1e1a",
  "ink": "#4f2420"
 },
 "manor": {
  "name": "Manor",
  "stripe": [
   "#c46057",
   "#34363b",
   "#ecebe6"
  ],
  "rail": "#8f312b",
  "railText": "#f3f1ec",
  "highlight": "#34363b",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#4b1e1a",
  "ink": "#4f2420"
 },
 "virgin": {
  "name": "Virgin",
  "stripe": [
   "#b14f43",
   "#34363b",
   "#ecebe6"
  ],
  "rail": "#903127",
  "railText": "#f3f1ec",
  "highlight": "#34363b",
  "highlightText": "#f3f1ec",
  "edge": "#f3f1ec",
  "card": "#4b1e18",
  "ink": "#4f251f"
 },
 "hrt": {
  "name": "HRT",
  "stripe": [
   "#a49272",
   "#34363b",
   "#ecebe6"
  ],
  "rail": "#cebb9a",
  "railText": "#2a2b30",
  "highlight": "#34363b",
  "highlightText": "#f3f1ec",
  "edge": "#2a2b30",
  "card": "#3a2b0d",
  "ink": "#432f01"
 },
 "caterham": {
  "name": "Caterham",
  "stripe": [
   "#375f44",
   "#ddcc6f",
   "#ecebe6"
  ],
  "rail": "#375f44",
  "railText": "#f3f1ec",
  "highlight": "#e1cc53",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#0e371e",
  "ink": "#133c23"
 },
 "lotus_racing": {
  "name": "Lotus Racing",
  "stripe": [
   "#3c6a38",
   "#ddcc6f",
   "#ecebe6"
  ],
  "rail": "#346230",
  "railText": "#f3f1ec",
  "highlight": "#e1cc53",
  "highlightText": "#2a2b30",
  "edge": "#f3f1ec",
  "card": "#163614",
  "ink": "#1e3b1b"
 }
};
export const SCORE: Record<"top" | "good" | "par" | "poor" | "nr", { fill: string; text: string }> = {"top": {"fill": "#317061", "text": "#f3f1ec"}, "good": {"fill": "#8eb5a3", "text": "#2a2b30"}, "par": {"fill": "#dad0bb", "text": "#2a2b30"}, "poor": {"fill": "#ac654b", "text": "#f3f1ec"}, "nr": {"fill": "#d6d4ce", "text": "#2a2b30"}};
export const FLAG = {"green": "#439960", "yellow": "#d9b54b", "red": "#bb5750"};

export const countryTheme = (country?: string | null): SubjectTheme =>
  (country && (COUNTRIES[country] ?? COUNTRIES[COUNTRY_ALIAS[country] ?? ""])) || NEUTRAL;
export const teamTheme = (id?: string | null): TeamTheme | null => (id ? TEAMS[id] ?? null : null);
export const teamName = (id?: string | null) => (id ? TEAMS[id]?.name ?? id : "");
export const teamStripe = (id?: string | null) => teamTheme(id)?.stripe ?? "#9aa0ad";

export function scoreBand(score: number | null | undefined): keyof typeof SCORE {
  if (score === null || score === undefined) return "nr";
  return score >= 9 ? "top" : score >= 7 ? "good" : score >= 5 ? "par" : "poor";
}

// The subject theme as CSS custom properties, set once on a page root; every colour in the CSS reads these.
export const themeVars = (t: SubjectTheme) => ({
  "--spine": t.rail, "--spine-text": t.railText, "--hl": t.highlight, "--hl-text": t.highlightText,
  "--edge": t.edge, "--card": t.card, "--ink": t.ink,
}) as React.CSSProperties;
