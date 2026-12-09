import {defineConfig} from 'vite';
const backend=process.env.VITE_API_PROXY||'http://127.0.0.1:8000';
if(!/^http:\/\/127\.0\.0\.1:(8000|8001)$/.test(backend))throw new Error('Local Vite proxy must point to a project loopback backend.');
export default defineConfig({server:{host:'127.0.0.1',strictPort:true,proxy:{'/api':backend}}});
