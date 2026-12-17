const ns = "school.records";
sh.enableSharding("school", "rsA");
sh.shardCollection(ns, {segment: 1});
sh.splitAt(ns, {segment: "B"});
sh.splitAt(ns, {segment: "C"});
sh.moveChunk(ns, {segment: "B"}, "rsB");
sh.moveChunk(ns, {segment: "C"}, "rsC");

const records = db.getSiblingDB("school").records;
records.insertMany([
  {_id: "A1", segment: "A", text: "Запись в сегмент A"},
  {_id: "B1", segment: "B", text: "Запись в сегмент B"},
  {_id: "C1", segment: "C", text: "Запись в сегмент C"}
], {writeConcern: {w: "majority"}});

const found = records.find().sort({_id: 1}).toArray();
if (found.length !== 3) throw new Error("Не все записи прочитаны");
print("Записано и прочитано: " + found.length);
printjson(found);

const config = db.getSiblingDB("config");
const info = config.collections.findOne({_id: ns});
print("Распределение сегментов по шардам:");
printjson(config.chunks.find({uuid: info.uuid}, {_id: 0, shard: 1, min: 1, max: 1}).sort({min: 1}).toArray());
