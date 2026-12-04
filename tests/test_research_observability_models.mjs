import { selfTest } from "../tools/research_observability_models.mjs";
const result=selfTest();
if(result.status!=="PASS"||result.tests!==14)throw Error("incomplete analytical model checks");
console.log(JSON.stringify(result));
