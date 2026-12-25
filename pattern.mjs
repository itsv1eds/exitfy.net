import {createCanvas,loadImage} from '@napi-rs/canvas'
import {writeFileSync} from 'node:fs'
const canvas=createCanvas(864,1776)
const ctx=canvas.getContext("2d")
ctx.drawImage(await loadImage("static/gram/default_pattern.svg"),0,0,canvas.width,canvas.height)
writeFileSync("static/art/pattern.webp",canvas.toBuffer("image/webp",88))
const grain=createCanvas(160,160), g=grain.getContext("2d"), px=g.createImageData(160,160)
let seed=17
for(let i=0;i<px.data.length;i+=4){
 seed=(Math.imul(seed,1664525)+1013904223)>>>0
 px.data[i]=px.data[i+1]=px.data[i+2]=seed>>>24
 px.data[i+3]=255
}
g.putImageData(px,0,0)
writeFileSync('static/art/grain.png',grain.toBuffer("image/png"))
