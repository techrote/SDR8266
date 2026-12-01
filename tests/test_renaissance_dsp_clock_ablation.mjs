import * as ablation from "../tools/research_estimator_clock_ablation.mjs";

export function runAblationTests(){
 const s=ablation.syntheticClockComparison();
 if(s.trials.length!==15)throw new Error("fixture denominator");
 const nominal=s.trials.filter(t=>t.true_period_factor===1);
 if(!nominal.every(t=>t.searched_exact_crc&&t.fixed_exact_crc))throw new Error("nominal acquisition");
 const extremes=s.trials.filter(t=>Math.abs(t.true_period_factor-1)>0.015);
 if(extremes.some(t=>t.fixed_exact_crc)||!extremes.every(t=>t.searched_exact_crc))throw new Error("clock-prior tradeoff");
 const searchPass=s.trials.filter(t=>t.searched_exact_crc).length,fixedPass=s.trials.filter(t=>t.fixed_exact_crc).length;
 if(searchPass!==14||fixedPass!==9)throw new Error("bounded jitter/noise fixture regression");
 return {schema:"sdr-renaissance-dsp-ablation-tests-v1",result:"PASS",tests_passed:4,
  tests:["15 declared synthetic fixtures","nominal acquisition both policies","plus/minus2percent prior failure vs searched recovery","retain one searched-clock model miss"],searched_exact_crc:searchPass,fixed_exact_crc:fixedPass};
}

console.log(JSON.stringify(runAblationTests(),null,2));
