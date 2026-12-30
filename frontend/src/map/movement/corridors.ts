import { curve } from "../engine/lines";
import { projectMain, type XY } from "../engine/geo";

/**
 * Where a movement between two regions is drawn.
 *
 * EIA reports how much moved between two regions and by which means. It never says along which line, so every path here
 * is illustrative: one representative corridor, taken from public maps of pipelines, railways, waterways and the coastal
 * shipping lanes of the Corps of Engineers. `basis` says in one line what each path follows.
 *
 * How to read a path: "longitude,latitude" points with a space between them. `@name` behind a point makes it a gate:
 * everything that passes there lies side by side, in the order of `ORDER`; `@-name` passes it the other way. A word is a
 * stretch that several paths share, and a minus sign turns it round. `~` at an end means that the path goes on beyond the
 * map. `|` is a gap: the ship is somewhere off the map. `^` is where the ribbon stops while the map shows the whole country,
 * because the miniature of a refining centre covers the rest of the way.
 */

/** Stretches that several paths share. Each is written on its way out to sea. */
const STRETCHES: Record<string, string> = {
  gulf: "-94.2,29.45 -93.75,28.75@gulf -92.9,27.9",
  // North of Cuba, then between Florida and the Bahamas.
  strait: "-90.6,26.5 -87.6,25.2 -84.7,24.2 -82.5,23.85@strait -81.0,24.05 -79.85,24.75 -79.3,26.15@florida -79.3,27.4",
  // Between Mexico and Cuba.
  yucatan: "-90.9,25.7 -88.4,23.6 -86.5,22.3 -85.75,21.6@yucatan",
  harbor: "-73.93,40.42 -73.75,40.15@harbor -73.5,39.8",
  // East of Catalina and San Clemente.
  losAngeles: "-118.15,33.62 -118.07,33.32@losAngeles -118.05,33.0",
  // Lake Erie, Lake Ontario, the Seaway and the Gulf of St. Lawrence.
  lakes: "-83.3,41.75 -81.9,42.05 -80.3,42.4 -79.25,42.85 -79.1,43.35 -78.0,43.62 -76.6,43.75 -75.9,44.35 -74.9,45.0 -73.7,45.45 -72.9,46.1 -71.2,46.8 -69.7,47.9 -67.9,48.95 -65.4,49.4 -62.9,48.9 -61.0,48.1 -59.9,47.4 -58.2,46.3 -55.4,45.3 ~",
  // CSX along the lakes and the Mohawk valley, the level way through the mountains.
  waterLevel: "-90.2,41.75 -87.75,41.62@chicago -86.2,41.65 -83.6,41.6 -81.7,41.42 -80.1,42.05 -78.85,42.85 -76.2,43.05 -74.1,42.8 -73.9,41.9@hudson -74.05,41.3",
  // BNSF from Chicago and Kansas City to Los Angeles.
  southernTranscon: "-94.7,39.0 -97.35,37.4 -99.3,36.5 -101.85,35.25@transcon -104.4,34.45 -106.7,34.7 -108.8,35.5 -111.6,35.2 -114.4,34.95 -116.9,34.85 -117.35,34.2",
};

/**
 * Who lies beside whom at each gate, from left to right for someone who looks out to sea, or down the line on land. Paths
 * part to the left and to the right in this order, so none has to cross another. An entry names the far end or the pair.
 */
const ORDER: Record<string, string> = {
  gulf: "P1, P1-Mexico, Canada, Eastern Canada, Northwest Europe, Mediterranean, West Africa, Middle East, India, Singapore and Southeast Asia, Northeast Asia crude, Other, Caribbean, South America, Northeast Asia, P5, Central America",
  harbor: "Eastern Canada, Canada, Northwest Europe, Mediterranean, West Africa, Middle East, India, Singapore and Southeast Asia, Other, South America, Caribbean, Northeast Asia, P5, Central America, Mexico, P3",
  losAngeles: "Mexico, Central America, P3, P1, Caribbean, Northwest Europe, Mediterranean, West Africa, South America, Other, Middle East, India, Singapore and Southeast Asia, Northeast Asia",
  maine: "P1-Eastern Canada, P3-Canada",
  cairo: "P3-P2, P2-P3",
  ohio: "P2-P1, P3-P2",
  chicago: "P1-P5, P1-P2, P2-P1, P4-P1",
  transcon: "P1-P5, P2-P5",
};
ORDER.strait = ORDER.florida = ORDER.yucatan = ORDER.gulf!;
ORDER.saintJohn = ORDER.maine!;
ORDER.memphis = ORDER.batonRouge = ORDER.cairo!;
ORDER.evansville = ORDER.ohio!;
ORDER.hudson = ORDER.chicago!;

const CANADA = "Pipelines at Port Huron and Sarnia", PANAMA = "The Panama Canal", OFF_FLORIDA = "The Straits of Florida";

/** Region pair, way of transport, and sometimes "crude": then the path of points, and what it follows. */
const PATHS: Record<string, readonly [path: string, basis: string]> = {
  // Pipelines
  "P3-P1 pipeline": ["-95.0,30.35 -93.3,30.62 -91.6,30.85 -89.6,31.65 -88.6,32.4 -87.4,33.05 -85.9,33.6 -84.4,33.98 -83.2,34.25 -81.9,34.85 -80.9,35.4 -79.8,36.2 -78.5,37.4 -77.7,38.55 -77.05,39.25 ^ -76.4,39.7 -75.6,40.05 -74.5,40.46",
    "Colonial and Plantation pipelines, Houston to Linden"],
  "P3-P2 pipeline": ["-95.75,30.7 -96.15,31.8 -96.3,33.1 -96.3,34.7 -95.95,35.75 -95.2,36.45 -94.2,37.05 -92.4,38.0 -90.8,38.6 -89.9,39.15 -89.3,39.8",
    "Explorer Pipeline, Houston by Tulsa to Wood River"],
  "P3-P2 pipeline crude": ["-103.0,31.95 -101.4,32.35 -100.0,33.0 -98.55,33.85 -97.45,35.0 -97.15,35.6", "Basin Pipeline, Permian Basin to Cushing"],
  "P2-P3 pipeline crude": ["-96.6,35.55 -96.35,34.3 -96.0,32.9 -95.7,31.5 -95.55,30.5", "Seaway and Marketlink pipelines, Cushing to Houston"],
  "P2-P4 pipeline": ["-97.2,37.85 -98.6,37.95 -100.4,38.45 -102.4,39.1 -104.3,39.65", "Chase Pipeline, El Dorado to Denver"],
  "P4-P2 pipeline": ["-104.3,41.15 -102.4,41.2 -100.6,41.15 -98.7,40.85 -97.2,40.75", "Products pipelines from Cheyenne by North Platte to Lincoln"],
  "P4-P2 pipeline crude": ["-104.45,42.0 -103.7,41.1 -101.9,40.15 -99.9,39.45 -98.3,38.75 -97.3,37.6 -97.05,36.55", "Pony Express Pipeline, Guernsey to Cushing"],
  "P2-P4 pipeline crude": ["-103.7,47.7 -104.2,47.0 -104.75,46.0 -105.2,45.0 -105.3,43.9 -105.1,42.8", "Double H Pipeline, Bakken to Guernsey"],
  "P1-P2 pipeline": ["-75.9,40.15 -77.0,40.3 -78.4,40.42 -79.6,40.45 -80.7,40.62 -82.2,40.78 -83.9,40.8", "Laurel and Buckeye pipelines, Philadelphia by Pittsburgh to Lima"],
  "P4-P3 pipeline": ["-109.3,41.5 -109.2,40.4 -108.8,38.8 -108.2,37.0 -107.2,35.5 -105.4,34.0 -103.6,32.9", "Mid-America Pipeline, Wyoming to Hobbs"],
  "P3-P4 pipeline": ["-101.5,35.75 -102.0,36.7 -102.9,37.8 -103.9,38.85 -104.6,39.5", "Phillips 66 products pipeline, Borger to Denver"],
  "P3-P5 pipeline": ["-96.6,30.6 -98.2,31.35 -100.3,32.0 -102.4,31.95 -104.6,31.75 -106.4,31.85 -107.9,32.25 -109.3,32.2 -110.7,32.2 -111.7,32.9",
    "Products pipelines from Houston to El Paso, then the SFPP East Line to Phoenix"],
  "P4-P5 pipeline": ["-112.0,41.1 -112.7,41.9 -113.8,42.55 -115.2,43.0 -116.6,43.75 -117.7,44.75 -118.7,45.9 -119.0,46.5", "Northwest products pipeline, Salt Lake City by Boise to Pasco"],

  // Tankers along the coast, barges on the rivers
  "P3-P1 marine": ["gulf strait -79.75,29.2 -79.7,30.8 -78.9,32.2 -77.2,33.5 -75.8,34.6 -74.95,35.6 -74.65,37.0 -74.2,38.2 -73.75,39.2 -harbor", "Coastal lanes through the Straits of Florida and past Cape Hatteras"],
  "P3-P2 marine": ["-91.15,30.6@-batonRouge -91.55,31.1 -91.1,31.9 -90.95,32.6 -91.1,33.5 -90.7,34.45 -90.1,35.1@-memphis -89.65,36.1 -89.2,36.75@-cairo -88.5,37.1 -88.0,37.75 -87.2,37.85@evansville -86.4,38.05 -85.75,38.25@ohio -85.2,38.7 -84.6,39.05",
    "Barges up the Mississippi and the Ohio to Cincinnati"],
  "P2-P3 marine": ["-90.35,38.75 -90.2,38.2 -89.75,37.7 -89.45,37.25 -89.2,36.75@cairo -89.65,36.1 -90.1,35.1@memphis -90.7,34.45 -91.1,33.5 -90.95,32.6 -91.1,31.9 -91.55,31.1 -91.15,30.6@batonRouge",
    "Barges down the Mississippi, St. Louis to Baton Rouge"],
  "P2-P1 marine": ["-87.9,37.85 -87.2,37.85@evansville -86.4,38.05 -85.75,38.25@ohio -85.2,38.7 -84.5,39.05 -83.7,38.68 -82.65,38.5 -82.05,38.85 -81.55,39.3 -80.85,39.7 -80.65,40.25 -80.15,40.5",
    "Barges up the Ohio, Evansville to Pittsburgh"],
  "P3-P5 marine": ["gulf yucatan -84.7,19.9 -83.6,17.9 ~ | ~ -108.8,17.7 -111.4,20.9 -114.3,24.6 -116.8,28.3 -118.4,31.2 -losAngeles", PANAMA],
  "P1-P5 marine": ["harbor -73.6,37.0 -73.4,32.0 -73.5,25.5 -74.0,20.6 -75.0,18.0 ~ | ~ -108.8,17.7 -111.4,20.9 -114.3,24.6 -116.8,28.3 -118.4,31.2 -losAngeles", PANAMA],

  // Railways
  "P2-P1 rail": ["-95.9,42.0 -93.6,41.95 waterLevel", "CSX from Chicago along the lakes to the Hudson and Newark"],
  "P2-P1 rail crude": ["-102.6,48.1 -100.6,47.9 -97.6,46.9 -94.2,45.3 -91.6,43.9 waterLevel", "BNSF from the Bakken to Chicago, then CSX to the Hudson and Newark"],
  "P2-P3 rail": ["-93.7,41.3 -94.45,39.2 -94.5,37.2 -94.35,35.4 -94.1,33.6 -93.85,32.4 -93.9,31.1", "The railway from Kansas City by Shreveport to Beaumont"],
  "P2-P3 rail crude": ["-102.6,47.7 -100.8,46.6 -98.4,44.4 -96.8,42.6 -95.6,41.0 -94.55,39.2 -94.5,37.2 -94.35,35.4 -94.1,33.6 -93.85,32.4 -93.9,31.1", "BNSF from the Bakken to Kansas City, then by Shreveport to Beaumont"],
  "P2-P5 rail": ["-94.4,41.0 southernTranscon", "BNSF Southern Transcon, Kansas City to Los Angeles"],
  "P2-P5 rail crude": ["-103.9,48.2 -106.6,48.25 -109.7,48.5 -112.3,48.45 -114.3,48.35 -116.4,48.15 -117.6,47.6 -120.2,47.45 -121.7,47.95 -122.3,48.35", "BNSF northern line, Bakken to Puget Sound"],
  "P4-P3 rail": ["-110.4,39.6 -108.6,39.25 -106.9,39.6 -105.3,39.7 -104.7,38.3 -104.1,37.0 -101.9,35.35 -98.7,33.9 -97.3,32.7 -96.4,31.2", "Railways from Utah by Denver and Amarillo to Houston"],
  "P4-P1 rail": ["-104.2,42.1 -102.4,41.35 -100.5,41.1 -97.8,41.15 -95.9,41.35 -93.6,41.75 waterLevel", "Union Pacific to Chicago, then CSX to the Hudson and Newark"],
  "P4-P2 rail": ["-104.2,42.1 -102.4,41.35 -100.5,41.1 -97.8,41.15 -95.9,41.35 -93.4,41.7", "Union Pacific main line through Nebraska"],
  "P4-P5 rail": ["-112.3,41.3 -114.0,41.25 -115.9,40.8 -117.8,40.9 -119.5,39.7 -120.8,39.2 -121.6,38.6", "Union Pacific Overland Route, Ogden to Sacramento"],
  "P3-P5 rail": ["-96.6,29.8 -98.6,29.5 -100.8,29.55 -102.8,30.2 -104.6,30.8 -106.3,31.95 -108.4,32.3 -110.8,32.35 -112.6,32.9 -114.5,32.85 -116.2,33.7 -117.2,34.0", "Union Pacific Sunset Route, Houston to Los Angeles"],
  "P3-P1 rail": ["-89.6,30.45 -88.0,30.85 -86.0,30.75 -84.0,30.6 -82.0,30.7 -81.4,32.0 -80.1,33.6 -78.8,35.0 -77.7,36.6 -77.5,37.5", "CSX from New Orleans by Jacksonville to Richmond"],
  "P1-P2 rail": ["-waterLevel -92.0,41.75", "CSX from Newark along the lakes to Chicago"],
  "P1-P5 rail": ["-waterLevel -92.0,40.9 southernTranscon", "CSX to Chicago, then BNSF to Los Angeles"],

  // Trade over land: a short arrow at a real crossing
  "US-Canada": ["-93.9,46.95 -95.2,47.75 -96.5,48.5 -97.6,49.2@neche -98.8,50.05 -100.2,51.05", "Enbridge Mainline at Neche and Gretna, the largest crossing"],
  "P2-Canada": ["-85.4,42.0 -84.0,42.45 -82.55,42.95 -81.1,43.4 -79.9,43.55", CANADA],
  "P4-Western Canada": ["-111.3,47.4 -111.7,48.3 -112.0,49.1 -112.4,50.0 -113.0,51.0", "Pipelines at Sweet Grass and Coutts"],
  "P5-Western Canada": ["-122.0,47.2 -122.05,48.1 -122.15,49.0 -121.9,50.0 -121.2,50.9", "The Puget Sound pipeline at Sumas"],
  "P2-Mexico": ["-98.5,29.4 -99.0,28.5 -99.5,27.55 -100.0,26.6 -100.5,25.8", "Railway at Laredo"],

  // Trade by sea, from the Gulf Coast
  "P3-Canada": ["gulf strait -78.8,29.2 -76.6,32.0 -73.8,35.2 -71.2,38.2 -68.9,40.4 -67.4,42.2@maine -66.75,43.7 -66.2,44.95@saintJohn", "East of Florida and past Cape Cod to Saint John"],
  "P3-Northwest Europe": ["gulf strait -78.5,29.0 -75.8,31.9 -71.8,34.9 -66.6,37.8 -61.6,39.9 -57.9,41.2 ~", OFF_FLORIDA],
  "P3-Mediterranean": ["gulf strait -78.5,28.95 -76.9,30.2 -74.3,31.4 -70.3,32.9 -65.4,34.7 -60.8,35.8 ~", OFF_FLORIDA],
  "P3-West Africa": ["gulf strait -78.7,28.85 -77.4,29.8 -75.2,30.5 -71.5,31.0 -67.5,31.3 -62.7,31.4 ~", OFF_FLORIDA],
  "P3-Middle East": ["gulf strait -78.8,28.75 -77.7,29.6 -75.7,30.0 -72.3,30.1 -68.6,30.1 -63.1,30.0 ~", "The Straits of Florida, then round Africa"],
  "P3-India": ["gulf strait -78.85,28.65 -77.8,29.45 -75.9,29.75 -72.4,29.6 -68.7,29.3 -63.5,29.0 ~", "The Straits of Florida, then round Africa"],
  "P3-Singapore and Southeast Asia": ["gulf strait -78.9,28.55 -77.85,29.3 -76.0,29.5 -72.6,29.2 -68.8,28.65 -63.9,28.0 ~", "The Straits of Florida, then round Africa"],
  "P3-Northeast Asia crude": ["gulf strait -78.95,28.45 -77.9,29.15 -76.2,29.3 -72.8,28.8 -69.0,28.0 -64.3,27.0 ~", "The Straits of Florida, then round Africa: a full supertanker does not fit through the Panama Canal"],
  "P3-Other": ["gulf strait -78.95,28.35 -77.9,29.0 -76.3,29.1 -73.0,28.3 -69.0,27.0 -64.9,25.6 ~", OFF_FLORIDA],
  "P3-Caribbean": ["gulf yucatan -84.7,20.1 -83.1,19.1 -81.3,18.1 -79.6,17.0 ~", "The Yucatan Channel"],
  "P3-South America": ["gulf yucatan -84.9,20.0 -83.6,18.9 -81.8,17.6 ~", "The Yucatan Channel"],
  "P3-Northeast Asia": ["gulf yucatan -85.0,19.9 -84.2,18.8 -83.2,17.7 ~", PANAMA],
  "P3-Central America": ["gulf yucatan -85.3,20.0 -85.2,18.9 -84.8,17.8 ~", "The Yucatan Channel"],
  "P3-Mexico": ["-94.8,29.0 -94.95,28.1 -95.4,26.6 -96.1,24.8 -96.75,22.9 -97.1,21.1", "Along the coast to Tuxpan"],

  // From New York Harbor
  "P1-Eastern Canada": ["harbor -73.05,39.5 -72.2,39.45 -70.9,39.8 -68.8,40.75 -67.4,42.2@maine -66.75,43.7 -66.2,44.95@saintJohn", "Past Cape Cod to Saint John"],
  "P1-Northwest Europe": ["harbor -73.1,39.4 -72.1,39.3 -70.5,39.55 -68.0,40.2 -63.4,41.8 -57.4,43.4 ~", "The usual lane over the North Atlantic"],
  "P1-Mediterranean": ["harbor -73.15,39.3 -72.0,39.05 -67.6,39.1 -58.9,39.1 ~", "Towards Gibraltar"],
  "P1-West Africa": ["harbor -73.15,39.25 -72.1,38.85 -67.6,37.6 -60.2,36.4 ~", "Over the Atlantic"],
  "P1-Middle East": ["harbor -73.15,39.22 -72.1,38.78 -67.7,37.2 -60.7,35.6 ~", "Over the Atlantic"],
  "P1-India": ["harbor -73.15,39.2 -72.1,38.72 -67.8,36.8 -61.0,34.8 ~", "Over the Atlantic"],
  "P1-Singapore and Southeast Asia": ["harbor -73.15,39.17 -72.2,38.65 -67.9,36.4 -61.3,34.0 ~", "Over the Atlantic"],
  "P1-Other": ["harbor -73.15,39.12 -72.3,38.5 -68.3,35.6 -61.7,33.2 ~", "Over the Atlantic"],
  "P1-South America": ["harbor -72.6,38.3 -70.2,34.0 -66.5,28.0 -64.8,25.0 ~", "Over the open Atlantic, towards Brazil"],
  "P1-Caribbean": ["harbor -73.0,38.1 -72.0,33.0 -70.0,26.5 -68.3,20.6 -67.9,18.0 ~", "The Mona Passage"],
  "P1-Northeast Asia": ["harbor -73.5,37.0 -73.3,32.0 -73.45,25.5 -73.95,20.6 -74.6,18.0 ~", PANAMA],
  "P1-Central America": ["harbor -73.6,37.0 -73.4,32.0 -73.5,25.5 -74.0,20.6 -75.4,18.0 ~", "The Windward Passage"],
  "P1-Mexico": ["harbor -74.3,38.0 -74.8,36.8 -75.2,35.6 -76.1,34.5 -77.6,33.3 -79.2,32.0 -79.85,30.6 -79.7,28.8 -strait -92.0,25.0 -94.4,23.0 -96.3,21.5 -96.95,21.05", "Down the coast and through the Straits of Florida"],

  // From Los Angeles
  "P5-Mexico": ["losAngeles -117.95,32.3 -117.7,31.1 -116.3,28.6 -114.2,26.1 -111.6,23.6 -108.9,21.6 -106.4,20.1 -104.8,19.2", "Along Baja California to Manzanillo"],
  "P5-Central America": ["losAngeles -118.0,32.3 -117.9,31.1 -116.6,28.5 -114.4,25.6 -111.7,22.4 -109.0,19.7 -107.4,18.2 ~", "Along the coast of Mexico"],
  "P5-Caribbean": ["losAngeles -118.4,31.2 -116.9,28.3 -114.5,24.6 -111.7,20.9 -109.2,17.7 ~", PANAMA],
  "P5-Northwest Europe": ["losAngeles -118.45,31.2 -117.0,28.3 -114.7,24.6 -112.0,20.9 -109.6,17.6 ~", PANAMA],
  "P5-Mediterranean": ["losAngeles -118.5,31.2 -117.1,28.3 -114.9,24.6 -112.3,20.9 -110.0,17.6 ~", PANAMA],
  "P5-West Africa": ["losAngeles -118.55,31.2 -117.2,28.3 -115.1,24.6 -112.6,20.9 -110.4,17.6 ~", PANAMA],
  "P5-South America": ["losAngeles -118.9,31.0 -118.0,27.6 -116.4,23.3 -114.6,19.0 -113.8,17.1 ~", "Down the Pacific to Chile and Peru"],
  "P5-Other": ["losAngeles -118.25,32.55 -118.95,32.15 -120.2,31.95 -122.8,31.85 -126.0,31.7 -129.4,31.6 ~", "Over the Pacific"],
  "P5-Middle East": ["losAngeles -118.3,32.6 -119.0,32.25 -120.2,32.2 -122.7,32.6 -126.2,33.2 -130.2,33.5 ~", "Over the Pacific, by Singapore"],
  "P5-India": ["losAngeles -118.32,32.64 -119.05,32.32 -120.2,32.32 -122.6,32.95 -126.2,34.1 -130.9,34.9 ~", "Over the Pacific, by Singapore"],
  "P5-Singapore and Southeast Asia": ["losAngeles -118.35,32.68 -119.1,32.4 -120.2,32.45 -122.5,33.3 -126.2,35.0 -131.6,36.3 ~", "Over the Pacific"],
  "P5-Northeast Asia": ["losAngeles -118.38,32.72 -119.15,32.5 -120.2,32.6 -122.4,33.75 -126.2,36.3 -132.9,39.0 ~", "The great circle to Japan and Korea"],

  // From the Great Lakes
  "P2-Other": ["lakes", "The Great Lakes and the St. Lawrence Seaway"],
};

const INLAND = /^(P3-P2|P2-P3|P2-P1) marine|^P2-Other/, OVERLAND = /^(US-Canada|P2-Canada|P2-Mexico|P[45]-Western Canada)/;

/** The middle of refining in each region. A pair without a corridor of its own gets an arc from here. */
export const HUBS: Record<string, readonly [number, number]> = {
  P1: [-75.2, 40.3], P2: [-89.6, 40.0], P3: [-95.2, 30.4], P4: [-105.2, 41.4], P5: [-118.6, 34.6], US: [-95.2, 30.4],
};
/** Where a trade region without a path of its own lies: out over the nearest ocean. */
const BEYOND: Record<string, readonly [number, number]> = { P5: [-129.4, 31.6], P4: [-129.4, 31.6], P1: [-61.7, 33.2], P2: [-61.7, 33.2], P3: [-64.9, 25.6], US: [-64.9, 25.6] };

export type Way = "pipeline" | "marine" | "rail" | "other" | "trade";
/** What a path lies on. Ships sail on `sea`, barges on `river`. */
export type Bed = "sea" | "river" | "land";

export interface Gate {
  name: string;
  /** Distance along the leg, in km. */
  km: number;
  /** 1 when the leg passes the gate on its way out, -1 on its way in. */
  heading: 1 | -1;
  /** Place at the gate, counted from the left for someone who looks out. */
  place: number;
}

/** One unbroken piece of a path, in the direction of travel. */
export interface Leg {
  points: XY[];
  /** Distance along the leg of each point, in km. */
  along: Float64Array;
  length: number;
  gates: Gate[];
  /** True where the path goes on beyond the map: at its start, at its end. */
  open: readonly [boolean, boolean];
  /** km that the ribbon leaves out while the map shows the whole country: at its end, or below 0 at its start. */
  spare: number;
}

export interface Corridor {
  /** The same for both directions. */
  key: string;
  legs: Leg[];
  bed: Bed;
  /** What the path follows, in one line. */
  basis: string;
  /** False for a pair nobody has drawn yet: it gets a plain arc. */
  isKnown: boolean;
}

/** Trade regions are written "TR:Northwest Europe" in the answers of the API. */
export const isTrade = (id: string) => id.startsWith("TR:");
export const nameOf = (id: string) => id.replace(/^TR:/, "");

/** Pairs without a corridor that were asked for. A test keeps this empty for every pair that EIA reports. */
export const unknown = new Set<string>();

const built = new Map<string, Corridor>();

/** The path of a movement, in its direction of travel. */
export function corridorOf(origin: string, destination: string, way: Way, product: string): Corridor {
  const crude = product === "CRUDE" || product === "TOTAL", id = `${origin}>${destination} ${way}${crude ? " crude" : ""}`;
  let corridor = built.get(id);
  if (!corridor) built.set(id, (corridor = find(origin, destination, way, crude)));
  return corridor;
}

function find(origin: string, destination: string, way: Way, crude: boolean): Corridor {
  const a = nameOf(origin), b = nameOf(destination);
  for (const [from, to, isBack] of [[a, b, false], [b, a, true]] as const) {
    for (const key of names(from, to, way)) {
      const found = (crude && PATHS[`${key} crude`]) || PATHS[key];
      if (found) return build(key + (crude && PATHS[`${key} crude`] ? " crude" : ""), found, isBack);
    }
  }
  unknown.add(`${origin}>${destination}:${way}`);
  return arc(a, b, way);
}

/** Names under which the path of a pair may be written, best first. */
function names(from: string, to: string, way: Way): string[] {
  if (way !== "trade") return [way, ...(way === "other" ? ["pipeline", "rail", "marine"] : [])].map((w) => `${from}-${to} ${w}`);
  // EIA gives imports of crude for the whole country only. Most cargoes land on the Gulf Coast.
  const home = from === "US" && !PATHS[`US-${to}`] ? "P3" : from, pair = `${home}-${to}`;
  if (!/^(P\d|US)$/.test(from)) return [];
  const canada = to.endsWith("Canada") ? [`${home}-Canada`, `${home}-Eastern Canada`, `${home}-Western Canada`] : [];
  return [pair, ...canada, ...(home === "P2" && !to.endsWith("Canada") ? ["P2-Other"] : [])];
}

function build(key: string, [text, basis]: readonly [string, string], isBack: boolean): Corridor {
  const legs = text.split("|").map((part, i) => leg(key, part.trim(), i));
  if (isBack) legs.reverse();
  const bed: Bed = INLAND.test(key) ? "river" : / (pipeline|rail)/.test(key) || OVERLAND.test(key) ? "land" : "sea";
  return { key, legs: isBack ? legs.map(turned) : legs, bed, basis, isKnown: true };
}

/** The same leg the other way round. */
function turned({ points, length, gates, open, spare }: Leg): Leg {
  const back = [...points].reverse();
  return {
    points: back, along: measure(back), length, open: [open[1], open[0]], spare: -spare,
    gates: gates.map((g) => ({ ...g, km: length - g.km, heading: -g.heading as 1 | -1 })).reverse(),
  };
}

interface Mark { at: XY; gate?: string; heading: 1 | -1 }

/** Read one leg, and draw a calm curve through its points. */
function leg(key: string, text: string, number: number): Leg {
  const words = text.split(/\s+/), open: [boolean, boolean] = [words[0] === "~", words.at(-1) === "~"], marks: Mark[] = [];
  let stop: XY | undefined;
  const read = (list: string[], heading: 1 | -1) => {
    for (const word of list) {
      if (word === "^") stop = marks.at(-1)!.at;
      if (word === "~" || word === "^") continue;
      if (word.includes(",")) {
        const [place, gate] = word.split("@") as [string, string | undefined], [lon, lat] = place.split(",").map(Number) as [number, number];
        marks.push({ at: projectMain(lon, lat), gate: gate?.replace("-", ""), heading: gate?.startsWith("-") ? (-heading as 1 | -1) : heading });
        continue;
      }
      const isBack = word.startsWith("-"), stretch = STRETCHES[isBack ? word.slice(1) : word];
      if (!stretch) throw new Error(`The path "${key}" uses a stretch that does not exist: ${word}`);
      const inside = stretch.split(" ");
      if (inside.at(-1) === "~") open[isBack ? 0 : 1] = true;
      read(isBack ? inside.reverse() : inside, isBack ? -1 : 1);
    }
  };
  read(words, 1);
  const points = calm(curve(marks.map(({ at }) => at), 10)), along = measure(points);
  const gates = marks.filter(({ gate }) => gate).map(({ at, gate, heading }): Gate => ({
    name: gate!, km: along[nearest(points, at)]!, heading, place: placeAt(gate!, key),
  }));
  // Where no shared gate is near, the two directions of the pair still need one that keeps them side by side.
  const length = along.at(-1)!, far = Math.max(250, 0.15 * length), own = (km: number): Gate => ({ name: `${key}/${number}`, km, heading: 1, place: 0 });
  if (!gates.length) gates.push(own(length / 2));
  else {
    if (gates[0]!.km > far) gates.unshift({ ...own(0), name: `${key}/${number} start` });
    if (length - gates.at(-1)!.km > far) gates.push(own(length));
  }
  return { points, along, length, gates, open, spare: stop ? length - along[nearest(points, stop)]! : 0 };
}

/** Where a pair stands in the order of a gate. A pair that is not in the list goes to the far right. */
function placeAt(gate: string, key: string): number {
  const order = ORDER[gate]?.split(", ");
  if (!order) return 0;
  const pair = key.replace(/ (pipeline|marine|rail)/, "").replace(/ crude$/, ""), crude = key.endsWith(" crude") ? " crude" : "";
  const cut = pair.indexOf("-"), home = pair.slice(0, cut), far = pair.slice(cut + 1);
  // Seen from New York, the far end of "P3-P1" is the Gulf Coast.
  const other = (gate === "harbor" && far === "P1") || (gate === "losAngeles" && far === "P5") ? home : far;
  for (const name of [pair, other + crude, other]) if (order.includes(name)) return order.indexOf(name);
  return order.length;
}

function measure(points: readonly XY[]): Float64Array {
  const along = new Float64Array(points.length);
  for (let i = 1; i < points.length; i++) along[i] = along[i - 1]! + Math.hypot(points[i]![0] - points[i - 1]![0], points[i]![1] - points[i - 1]![1]);
  return along;
}

function nearest(points: readonly XY[], [x, y]: XY): number {
  let best = 0, least = Infinity;
  points.forEach((p, i) => { const d = (p[0] - x) ** 2 + (p[1] - y) ** 2; if (d < least) { least = d; best = i; } });
  return best;
}

/** Points along a line at equal steps of about `step` km. */
function even(points: readonly XY[], step: number): XY[] {
  const along = measure(points), length = along.at(-1)!, n = Math.max(2, Math.round(length / step)), out: XY[] = [];
  for (let i = 0, k = 0; i <= n; i++) {
    const at = (length * i) / n;
    while (k < points.length - 2 && along[k + 1]! < at) k++;
    const t = Math.min(1, (at - along[k]!) / Math.max(along[k + 1]! - along[k]!, 1e-9)), a = points[k]!, b = points[k + 1]!;
    out.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]);
  }
  return out;
}

const STEP = 10;

/**
 * Take the small wiggles out of a line. A wide ribbon would fold over itself in a sharp bend, and a corridor that claims
 * every bend of a real pipeline would claim too much.
 */
function calm(points: readonly XY[]): XY[] {
  let line = even(points, STEP);
  for (let round = 0; round < 26; round++) {
    line = line.map((p, i) => {
      const a = line[i - 1], b = line[i + 1];
      return a && b ? [(a[0] + 2 * p[0] + b[0]) / 4, (a[1] + 2 * p[1] + b[1]) / 4] : p;
    });
  }
  return even(line, STEP);
}

/** A plain arc for a pair that has no corridor yet. */
function arc(a: string, b: string, way: Way): Corridor {
  const at = (id: string, other: string) => projectMain(...(HUBS[id] ?? BEYOND[other] ?? BEYOND.P3!) as [number, number]);
  const p = at(a, b), q = at(b, a), dx = q[0] - p[0], dy = q[1] - p[1], points: XY[] = [];
  // The bulge is always to the right of the way, so the way back lies beside it and not on it.
  for (let i = 0; i <= 24; i++) {
    const t = i / 24, bulge = 0.14 * 4 * t * (1 - t);
    points.push([p[0] + dx * t + dy * bulge, p[1] + dy * t - dx * bulge]);
  }
  const line = even(points, STEP), along = measure(line);
  return {
    key: `${a}>${b} ${way} arc`, bed: "land", basis: "No corridor is on file for this pair, so this is a plain arc", isKnown: false,
    legs: [{ points: line, along, length: along.at(-1)!, gates: [], open: [!HUBS[a], !HUBS[b]], spare: 0 }],
  };
}

/** Every pair with a corridor of its own, for tests and for a table of sources. */
export const CORRIDORS: readonly { key: string; basis: string }[] = Object.entries(PATHS).map(([key, [, basis]]) => ({ key, basis }));
