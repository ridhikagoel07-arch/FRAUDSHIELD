import {cpSync,readFileSync,writeFileSync} from 'node:fs'
const api = new URL(process.env.RENDER_URL)
if (api.protocol !== 'https:' || !api.hostname.endsWith('.onrender.com')) throw Error('Set RENDER_URL to the HTTPS Render service URL')
cpSync('out','dist',{recursive:true})
const file='dist/_next/static/chunks/1swo_1x3ypsuf.js'
const source=readFileSync(file,'utf8')
const output=source.replace('U.default.env.NEXT_PUBLIC_API_URL',JSON.stringify(api.origin))
 .replace('U.default.env.NEXT_PUBLIC_WS_URL',JSON.stringify('wss://'+api.host))
if (!output.includes(api.origin)||!output.includes('wss://'+api.host)) throw Error('Missing endpoint')
writeFileSync(file,output)
