// Stages of the time column, map names, views and stories.  Times in thousands of years ago.
export const STAGES = [
  { name: 'The ice at its height', short: 'Glacial maximum', from: 21, to: 18, c: '#8fb3c9', text: 'Ice up to about four kilometres thick lies over Canada, and another sheet reaches from Scandinavia over the Barents Sea. So much water is locked up in them that the sea stands more than 100 metres lower. Britain is a corner of Europe, Siberia and Alaska are one land, and you could walk from Thailand to Java.' },
  { name: 'The ice begins to yield', short: 'First retreat', from: 18, to: 14.7, c: '#7fa5b8', text: 'The margins draw back, slowly at first. The sea rises by only a few metres in a thousand years, but the shelves are so flat that shorelines already move a long way inland.' },
  { name: 'Sudden warmth, rising sea', short: 'Meltwater pulse', from: 14.7, to: 12.9, c: '#c79a62', text: 'Northern lands warm abruptly. In the meltwater pulse that follows, this model raises the sea by about 20 metres between 14,500 and 14,000 years ago. The Sunda shelf breaks up into islands, and the ice over the Barents Sea is gone.' },
  { name: 'The cold returns', short: 'Younger Dryas', from: 12.9, to: 11.7, c: '#94a9b6', text: 'For some 1,200 years much of the north falls back into cold. The ice sheets pause, and the sea rises more slowly.' },
  { name: 'The great melt', short: 'Early Holocene', from: 11.7, to: 8.2, c: '#b9a55e', text: 'The present warm period begins. The Scandinavian ice sheet disappears, the Bering land bridge drowns, and Doggerland, the plain between Britain and the continent, shrinks to an island.' },
  { name: 'The last of the great ice sheets', short: 'Hudson Bay opens', from: 8.2, to: 6, c: '#96a45c', text: 'The sea enters Hudson Bay and the remains of the North American ice sheet melt away around it. The land there, pressed down by the ice for tens of thousands of years, starts to rise; it still does.' },
  { name: 'Coasts much like ours', short: 'Late Holocene', from: 6, to: 0, c: '#6f8f5a', text: 'From here on the sea changes by only a few metres. The coasts that still move most are those rising where the ice used to be, around Hudson Bay and the Gulf of Bothnia.' },
];

export const PLACES = [
  { name: 'Laurentide ice sheet', lon: -88, lat: 56, from: 21, to: 8.4, kind: 'ice', min: 1500 },
  { name: 'Cordilleran ice sheet', lon: -125, lat: 55, from: 21, to: 13, kind: 'ice', min: 1500, max: 14000 },
  { name: 'Fennoscandian ice sheet', lon: 20, lat: 64, from: 21, to: 11, kind: 'ice', min: 1200 },
  { name: 'Barents Sea ice', lon: 42, lat: 75, from: 21, to: 15.2, kind: 'ice', min: 1200, max: 14000 },
  { name: 'Greenland', lon: -41, lat: 73, kind: 'ice', min: 1500 },
  { name: 'Patagonian ice', lon: -73.3, lat: -48, from: 21, to: 16, kind: 'ice', max: 12000 },
  { name: 'Antarctica', lon: 60, lat: -80, kind: 'ice', min: 2500 },
  { name: 'Beringia', lon: -170, lat: 65.5, from: 21, to: 12, kind: 'lost', max: 18000 },
  { name: 'Bering Strait', lon: -169, lat: 65.8, from: 10.5, to: 0, kind: 'water', max: 9000 },
  { name: 'Doggerland', lon: 2.8, lat: 54.3, from: 21, to: 8.5, kind: 'lost', max: 9000 },
  { name: 'North Sea', lon: 3.2, lat: 56, from: 7.5, to: 0, kind: 'water', max: 9000 },
  { name: 'Sundaland', lon: 108, lat: 2.5, from: 21, to: 11.5, kind: 'lost', max: 18000 },
  { name: 'Sahul', lon: 137, lat: -10.8, from: 21, to: 10, kind: 'lost', max: 18000 },
  { name: 'Hudson Bay', lon: -85.5, lat: 60, from: 7.4, to: 0, kind: 'water', max: 14000 },
  { name: 'Baltic Sea', lon: 19.6, lat: 57.5, from: 7.5, to: 0, kind: 'water', max: 6000 },
  { name: 'Black Sea', lon: 34.5, lat: 43.3, kind: 'water', max: 7000 },
  { name: 'Mediterranean', lon: 18, lat: 34.8, kind: 'water', max: 9000 },
  { name: 'Persian Gulf', lon: 51.5, lat: 27, from: 7.5, to: 0, kind: 'water', max: 6000 },
  { name: 'Britain', lon: -1.7, lat: 52.8, max: 7000 },
  { name: 'Ireland', lon: -7.9, lat: 53.2, max: 5000 },
  { name: 'Carpathian Basin', lon: 20, lat: 47, max: 6000 },
  { name: 'Alps', lon: 10, lat: 46.6, max: 4000 },
  { name: 'Japan', lon: 138, lat: 36.4, max: 8000 },
  { name: 'New Guinea', lon: 142, lat: -5.8, max: 9000 },
  { name: 'Borneo', lon: 114, lat: 0.8, max: 9000 },
  { name: 'Sahara', lon: 10, lat: 23.5, min: 2500 },
  { name: 'Alaska', lon: -153, lat: 65, max: 9000 },
];

export const STORIES = [
  { name: 'Britain becomes an island', lon: 2.2, lat: 53.8, km: 2300, from: 14, to: 6, speed: 0.45 },
  { name: 'The Bering land bridge drowns', lon: -170, lat: 64.5, km: 4300, from: 16, to: 9, speed: 0.45 },
  { name: 'Sundaland breaks into islands', lon: 110, lat: 3, km: 6200, from: 20, to: 7, speed: 0.8 },
  { name: 'The Scandinavian ice sheet melts', lon: 22, lat: 63, km: 5200, from: 21, to: 8.5, speed: 0.8 },
  { name: 'The North American ice sheet melts', lon: -92, lat: 56, km: 8600, from: 21, to: 6, speed: 0.9 },
];

export const VIEWS = [
  { name: 'Carpathian Basin', lon: 19.8, lat: 47.1, km: 1500 },
  { name: 'North Sea and the Channel', lon: 2.2, lat: 53.6, km: 1900 },
  { name: 'Mediterranean and Black Sea', lon: 22, lat: 39, km: 5200 },
  { name: 'Persian Gulf', lon: 51.5, lat: 27.3, km: 2300 },
  { name: 'Australia and New Guinea', lon: 137, lat: -14, km: 7800 },
  { name: 'Patagonia', lon: -69, lat: -47.5, km: 3800 },
  { name: 'Greenland', lon: -41, lat: 71.5, km: 5200 },
];
