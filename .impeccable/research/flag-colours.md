# Host-country flag colours (F1 2010–2026)

Data: `flag-colours.json`. It has 29 countries, one object each. Each object lists its circuits, the seasons per circuit, the flag colours (largest area first) and any sporting colours.

## Sources

- **Host list:** Jolpica F1 API, `https://api.jolpi.ca/ergast/f1/<season>.json`, for 2010–2026. One-off 2020/21 rounds come out under their country: Mugello and Imola under Italy, Nürburgring under Germany, Portimão under Portugal, Istanbul under Turkey, Bahrain's Sakhir round under Bahrain, Silverstone 70th Anniversary under the UK, Styrian under Austria.
- **2026:** The Bahrain and Saudi Arabian Grands Prix were cancelled. The "Bahrain Grand Prix in Malaysia" (Sepang, 4 Oct 2026) is filed under **Malaysia**, because it was held there. F1 announced this on 26 Jul 2026 ([formula1.com](https://www.formula1.com/en/latest/article/formula-1-and-fia-confirm-malaysia-will-join-2026-calendar-as-host-venue-for-bahrain-grand-prix.6lL7vjFEM2VVynRHvg1TCf)). Madring (Madrid) is new for 2026 and listed under Spain.
- **Flag colours:** Each country's English Wikipedia "Flag of X" page, which cites the legal or government spec. For Belgium, Malaysia, Monaco and Turkey the source is Flags of the World (fotw.info). Each `spec` field names the underlying law, decree or standard where there is one.
- **Sporting colours:** Wikipedia "National colours" and "List of international auto racing colours". Racing colours have no official hex, so every sporting hex is an approximation. Some are `null`: Japan ivory/red, Belgium yellow, Spain red/yellow, German racing white.

## Official spec exists (law, decree or government standard)

Austria (Pantone 186 C, MoD 2018), Azerbaijan (2013 law), Belgium (Protocol Guide, Pantone), China (National Flag Law PNG and GB 12982), France (government Pantone), Germany (RAL), Hungary (MSZ 1361:2009), India (IS 1, CIE), Italy (DPCM 2006, Pantone TCX), Japan (Munsell, 1973), Korea (Munsell/CIE decree), Netherlands (chromaticity), Qatar (Law 14/2012), Saudi Arabia, Singapore (Pantone 032), Spain (RD 441/1981), UAE, UK (Pantone/MoD), USA (cable numbers 70180/70075).

In many of these, the hex is a **conversion** from Pantone, Munsell or CIE, not something the law states. The `spec` field says so in each case.

## Not specified (hex is an approximation)

- **Malaysia:** No government shade. The Pantone values (286/485/109) are from the London 2012 Olympic manual, which the national Olympic committee approved. The hex comes from the Wikipedia SVG.
- **Monaco:** No official source. Album des Pavillons gives Pantone 186 C.
- **Portugal:** No legal shades. Government sources differ, and the hex comes from the Wikipedia SVG.
- **Mexico, Brazil, Russia:** The law names the colours but sets no shade. Brazil's hex comes from the government's own download files.
- **Canada, Australia, Bahrain:** The spec is a Pantone or ink reference, and the hex is a conversion. For Bahrain no legal source is cited at all.

## Disputed hex values

- **Japan:** The Munsell 5R 4/12 conversion (#B0000F), DIC 156 (#EE0000) and the common web value #BC002D all disagree.
- **France:** The darker government shade (#000091 / #E1000F) and the pre-2020 lighter shade (#0055A4 / #EF4135) are both in use.
- **Germany:** Red is #DD0000 (SVG and common usage) or #D00000 (Wikipedia table). That table's HKS and Pantone rows look garbled.
- **Turkey:** #E30A17 (Wikipedia) vs #C8102E (Pantone 186 conversion). The 1985 decree gives only colorimetric values.
- **USA:** Blue is PMS 281 C or 282 C depending on the source, and the widely used #B22234 / #3C3B6E are approximations.
- **Russia:** Blue is Pantone 286 C (#0032A0) or 293 C (#003DA5).
- **Italy:** The official white is an off-white, #F4F5F0. The 2002–03 shades were superseded in 2006.
- **UAE:** Wikipedia lists the white as #E1E1E1. Pantone White is used here (#FFFFFF).
