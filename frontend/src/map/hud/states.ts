/**
 * What each state covers, in km on the map plane: its name, then west, south, east and north. Alaska and Hawaii stand in
 * their insets, without the far ends of their island chains. Worked out once with `project` from `geo/base/us_states.geojson`,
 * because that file has 590 KB and a search needs only this.
 */
export const STATES: Record<string, readonly [name: string, x0: number, y0: number, x1: number, y1: number]> = {
  AL: ["Alabama", 705, 825, 1045, 1377], AK: ["Alaska", -3051, 269, -2282, 852], AZ: ["Arizona", -1747, 1002, -1146, 1701],
  AR: ["Arkansas", 123, 1107, 568, 1510], CA: ["California", -2356, 1242, -1647, 2453], CO: ["Colorado", -1146, 1567, -505, 2074],
  CT: ["Connecticut", 1833, 2216, 1986, 2366], DE: ["Delaware", 1704, 1901, 1797, 2055], DC: ["District of Columbia", 1611, 1914, 1629, 1936],
  FL: ["Florida", 797, 274, 1601, 961], GA: ["Georgia", 939, 906, 1419, 1406], HI: ["Hawaii", -2990, -260, -2336, 161],
  ID: ["Idaho", -1716, 2209, -1189, 3060], IL: ["Illinois", 379, 1569, 731, 2195], IN: ["Indiana", 687, 1667, 962, 2138],
  IA: ["Iowa", -52, 1938, 482, 2288], KS: ["Kansas", -532, 1551, 122, 1904], KY: ["Kentucky", 570, 1514, 1224, 1848],
  LA: ["Louisiana", 182, 673, 692, 1115], ME: ["Maine", 1931, 2501, 2258, 3013], MD: ["Maryland", 1397, 1838, 1797, 2038],
  MA: ["Massachusetts", 1831, 2303, 2138, 2478], MI: ["Michigan", 429, 2121, 1098, 2822], MN: ["Minnesota", -92, 2279, 488, 2931],
  MS: ["Mississippi", 412, 810, 729, 1355], MO: ["Missouri", 19, 1453, 608, 1964], MT: ["Montana", -1498, 2472, -596, 3044],
  NE: ["Nebraska", -671, 1887, 59, 2250], NV: ["Nevada", -2038, 1492, -1475, 2358], NH: ["New Hampshire", 1880, 2428, 2025, 2734],
  NJ: ["New Jersey", 1725, 1966, 1843, 2236], NM: ["New Mexico", -1234, 992, -617, 1629], NY: ["New York", 1324, 2151, 1991, 2659],
  NC: ["North Carolina", 1054, 1345, 1833, 1689], ND: ["North Dakota", -624, 2550, -43, 2913], OH: ["Ohio", 923, 1790, 1293, 2212],
  OK: ["Oklahoma", -621, 1173, 141, 1573], OR: ["Oregon", -2295, 2301, -1584, 2906], PA: ["Pennsylvania", 1268, 1963, 1782, 2295],
  RI: ["Rhode Island", 1969, 2275, 2038, 2374], SC: ["South Carolina", 1146, 1108, 1595, 1450], SD: ["South Dakota", -652, 2165, -35, 2577],
  TN: ["Tennessee", 515, 1342, 1267, 1603], TX: ["Texas", -1000, 311, 237, 1518], UT: ["Utah", -1582, 1629, -1086, 2251],
  VT: ["Vermont", 1767, 2414, 1917, 2695], VA: ["Virginia", 1089, 1577, 1791, 1967], WA: ["Washington", -2138, 2734, -1546, 3173],
  WV: ["West Virginia", 1156, 1668, 1552, 2064], WI: ["Wisconsin", 243, 2180, 718, 2689], WY: ["Wyoming", -1250, 2028, -634, 2540],
};
