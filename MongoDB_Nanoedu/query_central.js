// mongosh --quiet --file MongoDB_Nanoedu/query_central.js
const collection = db.getSiblingDB("nanoedu").mytable;
const filter = { "fo.name": "Центральный" };
const projection = { _id: 0, "region.name": 1, "city.name": 1 };
const cities = collection.find(filter, projection)
  .sort({ "region.name": 1, "city.name": 1 })
  .toArray();

print(`Найдено городов Центрального ФО: ${cities.length}`);
cities.forEach((row, index) => {
  print(`${String(index + 1).padStart(3, "0")}. ${row.city.name} — ${row.region.name}`);
});
