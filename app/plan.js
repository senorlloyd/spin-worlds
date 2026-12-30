/* Workouts. A workout is a list of blocks; each block repeats its steps.
   Step: name, sec, ten (tension 1-10), lo and hi (target rpm), up (standing), road (flat, climb, down), to (exact end height in metres, optional) */
const s=(name,sec,ten,lo,hi,road='flat',up=false,to)=>({name,sec,ten,lo,hi,up,road,...(to?{to}:{})}),one=x=>({times:1,steps:[x]});
export const CLASSIC=[
 one(s('Warm up',300,4,80,92,'flat',false,24)),
 one(s('First climb',120,6,66,76,'climb',false,72)),
 one(s('Keep climbing',60,7,62,72,'climb',false,98)),
 {times:3,steps:[s('Jumps',10,7,62,74,'climb',true),s('Jumps',10,7,62,74,'climb')]},
 one(s('Descent',120,3,90,104,'down',false,20)),
 {times:6,steps:[s('Sprint',30,6,98,112),s('Recover',30,4,80,90)]},
 one(s('Easy spin',120,3,80,92,'flat',false,22)),
 one(s('Lighthouse climb',120,5,68,78,'climb',false,50)),
 one(s('Lighthouse climb',120,6,66,76,'climb',false,80)),
 one(s('Lighthouse climb',120,7,62,72,'climb',false,110)),
 one(s('Final push',60,8,58,68,'climb',true,126)),
 one(s('Long descent',120,3,85,100,'down',false,60)),
 one(s('Cool down',120,2,75,90,'down',false,20))
];
/* watts from pedal speed and tension */
export const power=(cad,t)=>Math.min(330,cad*t*.36);
export const seconds=blocks=>blocks.reduce((a,b)=>a+b.times*b.steps.reduce((c,q)=>c+q.sec,0),0);
/* flat list for the ride: [name, seconds, tension, low rpm, high rpm, standing, end height].
   Climbs rise as fast as the rider's effort allows, and the whole ride stays between 20 and 126 m */
export function expand(blocks){let y=20,top=20;const a=blocks.flatMap(b=>Array.from({length:b.times},()=>b.steps).flat()).map(q=>{
  y=q.to??(q.road==='climb'?y+q.sec*Math.min(.45,.0021*power((q.lo+q.hi)/2,q.ten)):q.road==='down'?Math.max(20,y-q.sec*.5):y);top=Math.max(top,y);return[q.name,q.sec,q.ten,q.lo,q.hi,q.up?1:0,y]});
  const k=Math.min(1,106/Math.max(1,top-20));for(const q of a)q[6]=20+(q[6]-20)*k;return a}
