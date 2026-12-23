import re
from flask import Flask, jsonify, send_from_directory, request, Response, stream_with_context
import csv
import json
import subprocess
import shutil
import threading
import time
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor, as_completed
EJECUTOR_HILOS = ThreadPoolExecutor  # alias: dentro de api_recomendaciones el nombre original queda como variable local
import html
import unicodedata
import difflib
import random
import math
import os
import secrets
from listas_musicales import cargar as cargar_lista, actualizar as actualizar_lista

BASE = Path(__file__).resolve().parent
CSV_PATH = BASE.parent / "mi_radar_musical.csv"
DATOS_PATH = BASE.parent / "lanzamientos.json"
TAREA = "MiRadarMusical_Actualizacion"

app = Flask(__name__, static_folder=str(BASE), static_url_path="")

@app.after_request
def agregar_enlace_mi_musica(response):
    if response.mimetype == "text/html":
        html = response.get_data(as_text=True)
        # Una única navegación, con los mismos enlaces y en el mismo orden en todas las páginas.
        pestañas = [
            ("/", "🏠 Portada"),
            ("/buscar", "🔍 Buscar"),
            ("/listas/youtube", "▶ YouTube"),
            ("/listas/los40", "🎵 LOS40"),
            ("/listas/canal-fiesta", "📻 Canal Fiesta"),
            ("/lo-mejor", "🎤 Cantantes"),
            ("/mi-musica", "🎧 Mi música"),
            ("/recomendaciones", "✨ Recomendaciones"),
            ("/programas", "🧰 Programas"),
        ]
        ruta = request.path.rstrip("/") or "/"
        enlaces = []
        for href, etiqueta in pestañas:
            activa = (ruta == href) or (href != "/" and ruta.startswith(href + "/"))
            clase = ' class="activo"' if activa else ""
            enlaces.append(f'<a{clase} href="{href}">{etiqueta}</a>')
        nav_comun = '<nav class="navegacion-comun">' + "\n".join(enlaces) + "</nav>"
        if re.search(r"<nav\b[^>]*>.*?</nav>", html, flags=re.IGNORECASE | re.DOTALL):
            html = re.sub(r"<nav\b[^>]*>.*?</nav>", lambda _: nav_comun, html, count=1, flags=re.IGNORECASE | re.DOTALL)
        css_nav = """
<style id="navegacion-comun-estilos">
nav.navegacion-comun{display:flex;flex-flow:row wrap;align-items:center;gap:8px;padding:10px 6%;box-sizing:border-box;width:100%}
nav.navegacion-comun a{display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;margin:0!important;white-space:nowrap;text-decoration:none}
nav.navegacion-comun a.activo{font-weight:700}
button,a[role=button],.icono-boton,[class*=icono][role=button]{transition:filter .15s ease,transform .15s ease,box-shadow .15s ease}
button:hover,a[role=button]:hover,.icono-boton:hover,[class*=icono][role=button]:hover{filter:brightness(1.18);transform:translateY(-1px)}
button:focus-visible,a:focus-visible{outline:2px solid #c9a5ff;outline-offset:3px}
/* Identidad común para los iconos de muestra, descarga y YouTube en toda la web */
.boton-30,.boton-muestra,.b30{
  display:inline-flex!important;align-items:center!important;justify-content:center!important;gap:7px!important;
  min-height:42px!important;border-radius:12px!important;padding:0 12px!important;
  background:linear-gradient(135deg,#7867ff 0%,#9b45cf 52%,#d43e8f 100%)!important;
  border:1px solid #ffffff70!important;color:#fff!important;font-weight:850!important;
  box-shadow:0 4px 12px #7c45d044,inset 0 1px 0 #ffffff35!important;
  text-decoration:none!important;cursor:pointer!important;
}
.boton-mediahuman,.boton-descarga-radar,.descarga{
  display:inline-flex!important;align-items:center!important;justify-content:center!important;
  min-width:42px!important;min-height:42px!important;padding:8px 11px!important;border-radius:12px!important;
  background:linear-gradient(135deg,#168653,#20ad70)!important;border:1px solid #69e5a4!important;
  color:#fff!important;font-size:19px!important;font-weight:900!important;
  box-shadow:0 4px 12px #16865340,inset 0 1px 0 #ffffff35!important;
  text-decoration:none!important;cursor:pointer!important;
}
.boton-youtube,.youtube{
  display:inline-flex!important;align-items:center!important;justify-content:center!important;
  min-width:42px!important;min-height:42px!important;padding:8px 11px!important;border-radius:12px!important;
  background:linear-gradient(135deg,#ff4545,#d80d20)!important;border:1px solid #ff8c8c!important;
  color:#fff!important;font-size:17px!important;font-weight:900!important;
  box-shadow:0 4px 12px #e6212940,inset 0 1px 0 #ffffff35!important;
  text-decoration:none!important;cursor:pointer!important;
}
.boton-30:hover,.boton-muestra:hover,.b30:hover,
.boton-mediahuman:hover,.boton-descarga-radar:hover,.descarga:hover,
.boton-youtube:hover,.youtube:hover{
  filter:brightness(1.15)!important;transform:translateY(-2px) scale(1.035)!important;
  box-shadow:0 7px 18px #0004,inset 0 1px 0 #ffffff55!important;
}
.boton-30:active,.boton-muestra:active,.b30:active,
.boton-mediahuman:active,.boton-descarga-radar:active,.descarga:active,
.boton-youtube:active,.youtube:active{transform:translateY(0) scale(.98)!important}
.boton-30:focus-visible,.boton-muestra:focus-visible,.b30:focus-visible,
.boton-mediahuman:focus-visible,.boton-descarga-radar:focus-visible,.descarga:focus-visible,
.boton-youtube:focus-visible,.youtube:focus-visible{outline:2px solid #f0d7ff!important;outline-offset:3px!important}

#modal-info-musical[hidden]{display:none!important}
.wiki-icon,.boton-wikipedia,.wiki{display:inline-flex!important;align-items:center!important;justify-content:center!important;width:30px!important;height:30px!important;min-width:30px!important;padding:0!important;border-radius:50%!important;border:1px solid #ffffffa8!important;background:linear-gradient(145deg,#b58aff,#7440b8 65%,#54258c)!important;color:#fff!important;font-size:16px!important;font-family:Segoe UI,Arial,sans-serif!important;font-weight:900!important;line-height:1!important;text-align:center!important;box-shadow:0 3px 10px #0004,inset 0 1px 0 #ffffff55!important;cursor:pointer!important;vertical-align:middle!important;transition:transform .15s ease,filter .15s ease!important}
.wiki-icon:hover,.boton-wikipedia:hover,.wiki:hover{transform:translateY(-1px) scale(1.06);filter:brightness(1.12)}
.wiki-icon:focus-visible,.boton-wikipedia:focus-visible,.wiki:focus-visible{outline:2px solid #e8d4ff;outline-offset:3px}
@media(max-width:760px){nav.navegacion-comun{gap:6px;padding:8px 5%}nav.navegacion-comun a{font-size:14px;padding:8px 10px}}
</style>
"""
        # Solo estas secciones necesitan el ajuste: las otras páginas ya coinciden visualmente.
        if request.path.rstrip("/") in ("/lo-mejor", "/mi-musica", "/programas", "/buscar"):
            css_cabecera = """
/* Las cuatro secciones usan la misma geometría de cabecera que Portada.
   Se conserva el fondo y los colores propios de cada sección. */
header{
  position:relative!important;
  box-sizing:border-box!important;
  height:auto!important;
  min-height:0!important;
  max-height:none!important;
  display:block!important;
  padding:32px 6%!important;
  overflow:visible!important;
}
header>div,.marca{
  font-size:13px!important;
  font-weight:800!important;
  letter-spacing:3px!important;
  text-transform:uppercase!important;
}
header h1{
  font-size:clamp(32px,6vw,58px)!important;
  line-height:normal!important;
  margin:12px 0 8px!important;
}
header p{
  display:block!important;
  margin:0!important;
  max-width:none!important;
  overflow:visible!important;
  -webkit-line-clamp:unset!important;
  -webkit-box-orient:initial!important;
}
"""
            css_nav = css_nav.replace("</style>", css_cabecera + "\n</style>", 1)
        if "</head>" in html:
            # Elimina declaraciones antiguas o duplicadas: Android/Chrome puede
            # elegir el primer icono/manifiesto y conservar un acceso directo obsoleto.
            html = re.sub(
                r'<link\b(?=[^>]*\brel=["\'](?:icon|apple-touch-icon|manifest)["\'])[^>]*>\s*',
                "",
                html,
                flags=re.IGNORECASE,
            )
            enlaces_marca = """
<link rel="icon" type="image/png" sizes="192x192" href="/icono-mrm-192.png?v=13">
<link rel="icon" type="image/svg+xml" href="/icono-mrm.svg?v=13">
<link rel="apple-touch-icon" sizes="192x192" href="/icono-mrm-192.png?v=13">
<link rel="manifest" href="/manifest.webmanifest?v=13">
<meta name="theme-color" content="#6d28a8">
<meta name="application-name" content="Mi Radar Musical">
"""
            html = html.replace("</head>", enlaces_marca + css_nav + "</head>", 1)
        # Los iconos informativos solo aparecen si la actualización diaria guardó
        # una ficha con fuentes verificables. La normalización coincide con el preparador.
        script_resumenes = r"""
<script id="visibilidad-resumenes-cache">
(function(){
 function normalizar(v){return String(v||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toUpperCase().replace(/[^A-Z0-9]+/g,' ').trim();}
 function clave(b){return [b.dataset.resumenTipo||'',normalizar(b.dataset.resumenNombre),normalizar(b.dataset.resumenArtista)].join('|');}
 let disponibles=new Set(),cargado=false;
 function aplicar(){document.querySelectorAll('[data-resumen-tipo]').forEach(b=>{b.hidden=false;b.style.display='';});}
 const observador=new MutationObserver(aplicar);observador.observe(document.documentElement,{childList:true,subtree:true});
 aplicar();
})();
</script>
"""
        script_guardadas_global = r"""
<script id="mr-guardadas-global">
(function(){
 const esRecomendaciones=location.pathname==='/recomendaciones';
 const clave=c=>String(c.artista||'').trim().toLocaleLowerCase('es')+' — '+String(c.titulo||'').trim().toLocaleLowerCase('es');
 const leer=()=>{try{const a=JSON.parse(localStorage.getItem('miRadarMusical_recomendacionesGuardadas_v1')||'[]');return Array.isArray(a)?a:[]}catch(e){return[]}};
 const escribir=a=>{try{localStorage.setItem('miRadarMusical_recomendacionesGuardadas_v1',JSON.stringify(a))}catch(e){}};
  const combinar=(...listas)=>{const mapa=new Map();for(const lista of listas){if(!Array.isArray(lista))continue;for(const c of lista){if(!c||!c.titulo||!c.artista)continue;const k=clave(c);if(!mapa.has(k))mapa.set(k,c)}}return Array.from(mapa.values())};
 const habilitado=()=>{try{return localStorage.getItem('mrGuardarEnabled')==='1'}catch(e){return false}};
 const svgPlay='<svg aria-hidden="true" viewBox="0 0 24 24" width="17" height="17"><path d="M8 5.5v13l10-6.5z" fill="currentColor"/></svg>';
 const svgDownload='<svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20"><path d="M12 3v11m-5-5 5 5 5-5M4 17v3h16v-3" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
 const estilo=document.createElement('style');
 estilo.textContent=
 'body[data-wikipedia-off="1"] .wiki-icon,body[data-wikipedia-off="1"] .boton-wikipedia,body[data-wikipedia-off="1"] .wiki,body[data-wikipedia-off="1"] .info-btn{display:none!important}'+
 '.wiki-icon,.boton-wikipedia,.wiki,.info-btn{width:24px!important;height:24px!important;min-width:24px!important;max-width:24px!important;padding:0!important;margin-left:5px!important;border-radius:50%!important;font-size:13px!important;line-height:1!important;display:inline-flex!important;align-items:center!important;justify-content:center!important;vertical-align:middle!important}'+
 '.mr-agregar,.guardar-btn{display:none!important}.mr-agregar.mr-visible,.guardar-btn.mr-visible{display:inline-flex!important;align-items:center!important;justify-content:center!important;width:29px!important;height:29px!important;min-width:29px!important;padding:0!important;margin:0 0 0 6px!important;border:1px solid #8eb8ff!important;border-radius:6px!important;background:#1769d2!important;color:white!important;font-size:21px!important;font-weight:900!important;line-height:1!important;cursor:pointer!important}'+
 '.mr-panel-guardadas{margin:24px auto;padding:16px;width:min(1100px,92%);border:1px solid #ffffff30;border-radius:16px;background:#171d2c;color:#fff}'+
 '.mr-pestana-guardadas{display:inline-flex;align-items:center;gap:8px;margin:24px auto 0 4%;padding:10px 17px;border:1px solid #ffffff35;border-radius:22px;background:#ffffff12;color:#fff;font-weight:800;cursor:pointer}'+
 '.mr-pestana-guardadas[aria-expanded="true"]{background:linear-gradient(135deg,#52677f,#8295aa);border-color:#c5d0dc}'+
 '.mr-grid-guardadas{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:14px}'+
 '.mr-grid-guardadas[hidden]{display:none!important}'+
 '.mr-cancion-guardada{display:grid;grid-template-columns:112px minmax(0,1fr);gap:14px;padding:13px;background:linear-gradient(125deg,#1b2234,#171c2a);border:1px solid #ffffff20;border-radius:15px;min-width:0}'+
 '.mr-portada-contenedor{width:112px;aspect-ratio:1;position:relative;overflow:hidden;border-radius:10px}.mr-portada-contenedor [hidden]{display:none!important}.mr-cancion-guardada .mr-portada{position:absolute;inset:0;width:100%;height:100%;aspect-ratio:1;object-fit:cover;border-radius:10px;background:#ffffff12;display:flex;align-items:center;justify-content:center;font-size:34px;color:#a6a8bd}'+
 '.mr-cancion-guardada .mr-info{min-width:0}.mr-cancion-guardada .mr-titulo{font-size:16px;font-weight:850;line-height:1.4;overflow-wrap:anywhere}.mr-cancion-guardada .mr-artista{margin-top:5px;color:#ded4f5;font-size:14px;overflow-wrap:anywhere}.mr-cancion-guardada .mr-meta{font-size:12px;color:#aeb2ca;margin-top:7px;line-height:1.5}'+
 '.mr-cancion-guardada .mr-acciones{display:flex;flex-wrap:wrap;gap:7px;margin-top:12px}.mr-cancion-guardada .mr-acciones button{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-width:40px;min-height:39px;padding:8px 10px;border:1px solid #ffffff2a;border-radius:11px;color:#fff;font-weight:750;cursor:pointer}'+
 '.mr-cancion-guardada .mr-b30{background:linear-gradient(135deg,#7867ff,#9b45cf 52%,#d43e8f)}.mr-cancion-guardada .mr-descarga{background:linear-gradient(135deg,#168653,#20ad70)}.mr-cancion-guardada .mr-youtube{background:linear-gradient(135deg,#ff4545,#d80d20)}.mr-cancion-guardada .mr-quitar{background:linear-gradient(135deg,#238dba,#3862bd);font-size:20px}'+
 '.mr-guardadas-vacio{padding:22px;border:1px dashed #ffffff30;border-radius:14px;color:#d5c2ce;grid-column:1/-1}'+
 '.mr-modal-guardadas[hidden]{display:none!important}.mr-modal-guardadas{position:fixed;inset:0;z-index:50000;background:#000b;display:flex;align-items:center;justify-content:center;padding:16px}.mr-modal-guardadas .mr-caja-modal{width:min(700px,100%);max-height:85vh;overflow:auto;padding:18px;background:#171d2c;border:1px solid #ffffff35;border-radius:16px;color:#fff}.mr-modal-guardadas .mr-cabecera-modal{display:flex;align-items:center;justify-content:space-between;gap:12px}.mr-modal-guardadas h2{font-size:20px;margin:0}.mr-modal-guardadas button{border-radius:10px;padding:9px 12px}.mr-modal-guardadas .mr-resultado{display:block;width:100%;margin:8px 0;text-align:left;background:#243047;color:#fff}.mr-modal-guardadas .mr-resultado span{display:block;margin-top:5px;font-size:12px;color:#b8bad0}.mr-modal-guardadas .mr-texto-modal{white-space:pre-line;line-height:1.65}'+
 '@media(max-width:800px){.mr-grid-guardadas{grid-template-columns:1fr}}@media(max-width:480px){.mr-cancion-guardada{grid-template-columns:82px minmax(0,1fr);gap:10px;padding:10px}.mr-cancion-guardada .mr-portada-contenedor{width:82px!important}.mr-cancion-guardada .mr-portada{width:100%}.mr-cancion-guardada .mr-acciones button{flex:1}.mr-cancion-guardada .mr-titulo{font-size:15px}}';
 document.head.appendChild(estilo);
 const estiloAcciones=document.createElement('style');
 estiloAcciones.textContent='.acciones-radar,.acciones-cancion{grid-template-columns:42px 42px 32px!important;min-width:123px!important}.acciones-radar .mr-agregar,.acciones-cancion .mr-agregar{grid-column:3!important;grid-row:2!important}.acciones-pista{grid-template-columns:82px 42px 42px 32px 42px!important;min-width:264px!important}.acciones-pista .mr-agregar{grid-column:4!important;grid-row:1!important}.acciones-pista .boton-completa{grid-column:5!important;grid-row:1!important}';
 document.head.appendChild(estiloAcciones);
 let panel=null,tab=null,zona=null,modal=null,modalTitulo=null,estadoModal=null,resultadosModal=null;
 if(!esRecomendaciones){
  tab=document.createElement('button');tab.type='button';tab.className='mr-pestana-guardadas';tab.innerHTML='<span aria-hidden="true">▣</span> Guardadas <span id="mr-total-guardadas">0</span>';tab.setAttribute('aria-expanded','false');
  panel=document.createElement('section');panel.className='mr-panel-guardadas';panel.innerHTML='<h2>🎵 Guardadas</h2><div class="mr-grid-guardadas" id="mr-grid-guardadas"></div>';
  zona=panel.querySelector('#mr-grid-guardadas');
  const footer=document.querySelector('footer');
  (footer||document.body).insertAdjacentElement(footer?'beforebegin':'beforeend',tab);
  (footer||document.body).insertAdjacentElement(footer?'beforebegin':'beforeend',panel);
  panel.hidden=true;
  tab.addEventListener('click',()=>{const abierto=!panel.hidden;panel.hidden=abierto;tab.setAttribute('aria-expanded',String(!abierto));if(!abierto){dibujar();panel.scrollIntoView({behavior:'smooth',block:'start'})}});
 }
 function crearModal(){
  if(modal)return;
  modal=document.createElement('div');modal.className='mr-modal-guardadas';modal.hidden=true;modal.setAttribute('role','dialog');modal.setAttribute('aria-modal','true');
  modal.innerHTML='<div class="mr-caja-modal"><div class="mr-cabecera-modal"><h2 id="mr-modal-titulo">Opciones</h2><button type="button" id="mr-modal-cerrar">Cerrar ✕</button></div><p class="mr-texto-modal" id="mr-modal-estado"></p><div id="mr-modal-resultados"></div></div>';
  document.body.appendChild(modal);modalTitulo=modal.querySelector('#mr-modal-titulo');estadoModal=modal.querySelector('#mr-modal-estado');resultadosModal=modal.querySelector('#mr-modal-resultados');
  modal.querySelector('#mr-modal-cerrar').addEventListener('click',()=>modal.hidden=true);modal.addEventListener('click',e=>{if(e.target===modal)modal.hidden=true});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&modal)modal.hidden=true});
 }
 function abrirModal(t,m){crearModal();modalTitulo.textContent=t;estadoModal.textContent=m;resultadosModal.replaceChildren();modal.hidden=false}
 function boton(texto,clase,titulo,accion){const b=document.createElement('button');b.type='button';b.className=clase;b.innerHTML=texto;b.title=titulo;b.setAttribute('aria-label',titulo);b.addEventListener('click',()=>accion(b));return b}
 async function refrescar(avisar=false){try{let r=await fetch('/api/recomendaciones/guardadas',{cache:'no-store',credentials:'same-origin'});if(!r.ok)throw new Error('El servidor ha respondido '+r.status+'.');let d=await r.json();if(!Array.isArray(d.canciones))throw new Error('La respuesta del servidor no contiene una lista válida.');const marca='mrGuardadasMigracionCentral_v1';if(localStorage.getItem(marca)!=='1'){const locales=leer();if(locales.length){const p=await fetch('/api/recomendaciones/guardadas',{method:'POST',headers:{'Content-Type':'application/json'},credentials:'same-origin',body:JSON.stringify({canciones:locales})});if(!p.ok)throw new Error('No se han podido incorporar las canciones que ya estaban guardadas en este dispositivo.');const migradas=await p.json();if(!Array.isArray(migradas.canciones))throw new Error('El servidor no ha confirmado la migración inicial.');d=migradas;}localStorage.setItem(marca,'1');}escribir(d.canciones);return d.canciones}catch(e){if(avisar)abrirModal('No se pudo sincronizar','No se ha podido consultar o actualizar la lista central. '+(e.message||''));return leer()}}
 async function guardar(c){try{const r=await fetch('/api/recomendaciones/guardadas',{method:'POST',headers:{'Content-Type':'application/json'},credentials:'same-origin',body:JSON.stringify({canciones:[c]})});if(!r.ok)throw new Error('El servidor ha respondido '+r.status+'.');const d=await r.json();if(!Array.isArray(d.canciones))throw new Error('El servidor no ha confirmado el guardado.');escribir(d.canciones)}catch(e){abrirModal('No se pudo guardar','La canción no se ha guardado en la lista compartida. '+(e.message||'Comprueba la conexión y vuelve a intentarlo.'))}dibujar(true);actualizarBotones()}
 async function quitar(c){try{const r=await fetch('/api/recomendaciones/guardadas',{method:'DELETE',headers:{'Content-Type':'application/json'},credentials:'same-origin',body:JSON.stringify({titulo:c.titulo,artista:c.artista})});if(!r.ok)throw new Error('El servidor ha respondido '+r.status+'.');const d=await r.json();if(!Array.isArray(d.canciones))throw new Error('El servidor no ha confirmado el cambio.');escribir(d.canciones);dibujar(true);actualizarBotones()}catch(e){abrirModal('No se pudo eliminar','La canción sigue en la lista compartida porque el servidor no ha confirmado el cambio. '+(e.message||''));await refrescar();dibujar();actualizarBotones()}}
 async function buscarVideos(c,modo,b){if(b)b.disabled=true;abrirModal(modo==='youtube'?'Elegir versión de YouTube':'Descargar con MediaHuman','Buscando resultados para '+c.artista+' — '+c.titulo+'…');try{const q=new URLSearchParams({titulo:c.titulo,artista:c.artista});const r=await fetch('/api/youtube/buscar?'+q);const d=await r.json();if(!r.ok)throw new Error(d.error||'No se encontraron resultados.');resultadosModal.replaceChildren();if(!(d.resultados||[]).length)throw new Error('No se encontraron resultados.');estadoModal.textContent=modo==='youtube'?'Pulsa una versión para abrirla en YouTube.':'Elige una versión: se copiará su enlace para pegarlo en MediaHuman YouTube Downloader.';const pv=window.mrPestanasVideos?window.mrPestanasVideos(resultadosModal,d):{lista:d.resultados,panel:()=>resultadosModal};for(const v of pv.lista){const btn=document.createElement('button');btn.type='button';btn.className='mr-resultado';const t=document.createElement('strong');t.textContent=v.titulo||'Vídeo sin título';const sub=document.createElement('span');sub.textContent=v.canal||'Canal desconocido';btn.append(t,sub);btn.addEventListener('click',async()=>{if(modo==='youtube'){window.open(v.url,'_blank','noopener,noreferrer');return}try{await navigator.clipboard.writeText(v.url);estadoModal.textContent='Enlace copiado. Pégalo en MediaHuman YouTube Downloader.';btn.textContent='✓ Enlace copiado: '+(v.titulo||'canción')}catch(e){window.prompt('Copia el enlace para MediaHuman:',v.url)}});pv.panel(v).appendChild(btn)}}catch(e){estadoModal.textContent=e.message||'No se pudo consultar YouTube.'}finally{if(b)b.disabled=false}}
 async function escuchar(c,b){if(b)b.disabled=true;const original=b?b.innerHTML:'';if(b)b.textContent='Buscando…';try{let url=c.preview||'',nota='';let artista=c.artista,titulo=c.titulo;if(!url){const q=new URLSearchParams({titulo,artista});const r=await fetch('/api/muestra?'+q);const d=await r.json();if(!r.ok)throw new Error(d.error||'No hay muestra disponible.');url=d.previewUrl;artista=d.artista||artista;titulo=d.titulo||titulo;nota=d.nota||''}if(!url)throw new Error('No hay muestra de 30 segundos disponible para esta canción.');await window.mrMuestraEnLinea(b,url,{nota:nota,titulo:c.titulo,artista:c.artista})}catch(e){window.mrMuestraError(b,e.message||'No se ha podido reproducir la muestra.')}finally{if(b){b.disabled=false;b.innerHTML=original}}}
 async function informacion(c,b){if(b)b.disabled=true;abrirModal('Información sobre '+c.titulo,'Consultando información musical…');try{const q=new URLSearchParams({tipo:'cancion',nombre:c.titulo,artista:c.artista});const r=await fetch('/api/resumen-musical?'+q);const d=await r.json();estadoModal.textContent=d.resumen||d.informacion||d.error||'No se ha encontrado información.';for(const f of (d.fuentes||[])){if(!f.url||!f.url.startsWith('https://'))continue;const a=document.createElement('a');a.href=f.url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=f.titulo||'Consultar fuente';a.style.display='block';a.style.color='#d2b8ff';resultadosModal.appendChild(a)}}catch(e){estadoModal.textContent='No se ha podido consultar la información ahora mismo.'}finally{if(b)b.disabled=false}}
 function crearTarjeta(c){
  const f=document.createElement('article');f.className='mr-cancion-guardada';
  const miniatura=document.createElement('div');miniatura.className='mr-portada-contenedor';miniatura.style.position='relative';miniatura.style.width='112px';miniatura.style.aspectRatio='1';miniatura.style.overflow='hidden';miniatura.style.borderRadius='10px';
  const img=document.createElement('img');img.className='mr-portada';img.alt='Portada de '+(c.titulo||'la canción');img.loading='lazy';img.decoding='async';img.referrerPolicy='no-referrer';
  const fallback=document.createElement('div');fallback.className='mr-portada';fallback.textContent='♪';fallback.setAttribute('role','img');fallback.setAttribute('aria-label','Portada no disponible');
  if(c.portada){img.src=String(c.portada).replace(/^http:\/\//i,'https://');img.addEventListener('load',()=>{img.hidden=false;fallback.hidden=true});img.addEventListener('error',()=>{img.hidden=true;fallback.hidden=false})}else img.hidden=true;
  if(!c.portada)fallback.hidden=false;
  miniatura.append(img,fallback);
  const info=document.createElement('div');info.className='mr-info';
  const titulo=document.createElement('div');titulo.className='mr-titulo';titulo.textContent=c.anio?c.titulo+' ('+c.anio+')':(c.titulo||'Canción');
  const artista=document.createElement('div');artista.className='mr-artista';artista.textContent=c.artista||'Artista desconocido';
  const meta=document.createElement('div');meta.className='mr-meta';meta.textContent=(c.genero||'Estilo relacionado')+' · Similar a '+(c.relacionado_con||'tus gustos')+(c.album?' · '+c.album:'')+(c.anio?' · Año '+c.anio:'');
  const acciones=document.createElement('div');acciones.className='mr-acciones';
  acciones.append(boton(svgPlay+'<span>30 s</span>','mr-b30','Escuchar muestra de 30 segundos',b=>escuchar(c,b)),boton(svgDownload,'mr-descarga','Buscar enlace para descargar con MediaHuman',b=>buscarVideos(c,'mediahuman',b)),boton(svgPlay,'mr-youtube','Buscar en YouTube',b=>buscarVideos(c,'youtube',b)));
  if(localStorage.getItem('mrWikipediaEnabled')==='1')acciones.append(boton('ℹ','info-btn','Consultar información de la canción',b=>informacion(c,b)));
  acciones.append(boton('−','mr-quitar','Quitar de Guardadas',()=>quitar(c)));
  info.append(titulo,artista,meta,acciones);f.append(miniatura,info);return f;
 }
 let firmaDibujada=null;
 function sonandoEnPanel(){return !!(zona&&Array.from(zona.querySelectorAll('audio')).some(x=>!x.paused&&!x.ended))}
 function dibujar(forzar){if(!panel)return;const a=leer();tab.querySelector('#mr-total-guardadas').textContent=String(a.length);const firma=JSON.stringify(a)+'|'+(localStorage.getItem('mrWikipediaEnabled')==='1'?'1':'0');if(!forzar&&firma===firmaDibujada&&zona.childElementCount)return;if(!forzar&&sonandoEnPanel())return;firmaDibujada=firma;zona.hidden=false;zona.replaceChildren();if(!a.length){const v=document.createElement('div');v.className='mr-guardadas-vacio';v.textContent='Todavía no has guardado canciones. Pulsa el botón + de cualquier canción para añadirla aquí.';zona.appendChild(v);return}a.forEach(c=>zona.appendChild(crearTarjeta(c)))}
 function datos(n){
  const w=n.querySelector('[data-wiki-tipo="cancion"]'),info=n.querySelector('[data-resumen-tipo="cancion"]');
  const titulo=n.dataset.titulo||w?.dataset.wikiNombre||info?.dataset.resumenNombre||n.querySelector('.pista-titulo,.titulo-cancion,.titulo')?.textContent?.trim()||'';
  const meta=n.querySelector('.pista-meta,.meta')?.textContent||'',partes=meta.split(' · ');
  const artistaBruto=n.dataset.artista||w?.dataset.wikiArtista||info?.dataset.resumenArtista||n.querySelector('.artista-cancion,.artista')?.textContent?.trim()||(meta.includes('Publicación de ')?meta.split('Publicación de ').pop():partes.length>1?partes[1]:partes[0])||'';
  const artista=artistaBruto.replace(/[ℹ]+$/,'').trim();
  const img=n.querySelector('img'),anioEncontrado=meta.match(/(?:19|20)\d{2}/);
  return {titulo:titulo.replace(/^[+ℹ]\s*/,'').trim(),artista,portada:img?.currentSrc||img?.src||'',anio:n.dataset.anio||(anioEncontrado?anioEncontrado[0]:''),genero:n.dataset.genero||(partes.length?partes[0]:''),album:n.dataset.album||''};
 }
 function actualizarBotones(){document.querySelectorAll('.mr-agregar').forEach(b=>{let c={};try{c=JSON.parse(b.dataset.cancion||'{}')}catch(e){}const guardada=leer().some(x=>clave(x)===clave(c));b.textContent=guardada?'✓':'+';b.title=guardada?'Ya está guardada':'Añadir a Guardadas';b.setAttribute('aria-label',b.title);b.classList.toggle('guardada',guardada)})}
 function aplicarVisibilidad(){const on=habilitado();document.body.dataset.wikipediaOff=(localStorage.getItem('mrWikipediaEnabled')==='1'?'0':'1');document.querySelectorAll('.mr-agregar,.guardar-btn').forEach(b=>b.classList.toggle('mr-visible',on))}
 function botones(){
  aplicarVisibilidad();if(esRecomendaciones)return;
  document.querySelectorAll('.tarjeta,.pista,.fila-cancion,.publicacion-mejor,.cancion').forEach(n=>{
   if(n.closest('.mr-panel-guardadas')||n.querySelector('.mr-agregar'))return;
   const c=datos(n);if(!c.titulo||!c.artista)return;
   const b=document.createElement('button');b.type='button';b.className='mr-agregar';b.textContent=leer().some(x=>clave(x)===clave(c))?'✓':'+';b.title='Añadir a Guardadas';b.dataset.cancion=JSON.stringify(c);b.setAttribute('aria-label','Añadir '+c.titulo+' a Guardadas');b.addEventListener('click',()=>guardar(datos(n)));
   const youtube=n.querySelector('.boton-youtube,.youtube,a[href*="youtube.com"],a[href*="youtu.be"]');
   if(youtube)youtube.insertAdjacentElement('afterend',b);else{const acciones=n.querySelector('.acciones-pista,.acciones-radar,.acciones,.acciones-cancion,.acciones-publicacion');if(acciones)acciones.appendChild(b);else n.appendChild(b)}
  });
 }
 dibujar();refrescar(!esRecomendaciones).then(()=>{dibujar();actualizarBotones()});botones();new MutationObserver(botones).observe(document.body,{childList:true,subtree:true});window.addEventListener('mrGuardarAjuste',botones);const sincronizarVisible=()=>{if(!document.hidden)refrescar().then(()=>{dibujar();actualizarBotones()})};window.addEventListener('focus',sincronizarVisible);window.addEventListener('online',()=>refrescar(true).then(()=>{dibujar();actualizarBotones()}));window.addEventListener('pageshow',sincronizarVisible);document.addEventListener('visibilitychange',sincronizarVisible);window.addEventListener('storage',e=>{if(e.key==='miRadarMusical_recomendacionesGuardadas_v1'){dibujar();actualizarBotones()}if(e.key==='mrGuardarEnabled'||e.key==='mrWikipediaEnabled')botones()});setInterval(sincronizarVisible,15000);
})();
</script>
"""
        if request.path != "/login" and "</body>" in html and "mr-guardadas-global" not in html:
            html = html.replace("</body>", script_guardadas_global + "</body>", 1)
        if "</body>" in html and "visibilidad-resumenes-cache" not in html:
            html = html.replace("</body>", script_resumenes + "</body>", 1)
        if request.path != "/login" and "</body>" in html and "mr-iconos-unificados-js" not in html:
            html = html.replace("</body>", ICONOS_UNIFICADOS_HTML + "</body>", 1)
        if "</body>" in html and "mr-pestanas-videos-js" not in html:
            html = html.replace("</body>", PESTANAS_VIDEOS_HTML + "</body>", 1)
        if "mr-muestra-audio-js" not in html:
            if "</head>" in html:
                html = html.replace("</head>", MUESTRA_AUDIO_HTML + "</head>", 1)
            elif "</body>" in html:
                html = html.replace("</body>", MUESTRA_AUDIO_HTML + "</body>", 1)
        # Estilos visuales (Ajustes → Estilo visual): se aplican antes de pintar para que no parpadee.
        if "mr-temas-css" not in html:
            if "</head>" in html:
                html = html.replace("</head>", TEMAS_CABECERA_HTML + "</head>", 1)
            elif "<body" in html:
                html = html.replace("<body", TEMAS_CABECERA_HTML + "<body", 1)
            if "</body>" in html:
                html = html.replace("</body>", TEMAS_SELECTOR_HTML + "</body>", 1)
        response.set_data(html)
    return response


# Estilos visuales elegibles en Ajustes. «original» deja cada página con sus colores de siempre.
# Los colores de los botones de acción (descargar, YouTube, guardar…) no se tocan: sirven para distinguirlos.
_TEMAS = [
    ("original", "Original", "linear-gradient(110deg,#5727a5,#b72d83 65%,#f06a76)"),
    ("neon", "Neón", "linear-gradient(110deg,#05040a 30%,#ff2bd6 30% 60%,#00f0ff 60%)"),
    ("vaporwave", "Vaporwave", "linear-gradient(110deg,#ff71ce,#b967ff 50%,#01cdfe)"),
    ("vinilo", "Vinilo", "linear-gradient(110deg,#2a1a10,#8a5a2b 55%,#e0a24a)"),
    ("oceano", "Océano", "linear-gradient(110deg,#0b3d91,#0f7c9c 55%,#2ec4b6)"),
    ("grafito", "Grafito", "linear-gradient(110deg,#121316,#2a2d33 55%,#8ab4ff)"),
]

MUESTRA_AUDIO_HTML = r"""<script id="mr-muestra-audio-js">
(function(){
 if(window.__mrMuestraAudio)return;window.__mrMuestraAudio=true;
 var P=HTMLMediaElement.prototype,original=P.play;
 function externa(src){try{var u=new URL(src,location.href);return /^https?:$/.test(u.protocol)&&u.origin!==location.origin;}catch(_){return false;}}
 function proxy(el,src){var q=new URLSearchParams({u:src});var d=el.dataset||{};if(d.titulo)q.set('titulo',d.titulo);if(d.artista)q.set('artista',d.artista);return '/api/muestra/audio?'+q.toString();}
 function amable(err){if(err&&err.name==='NotSupportedError'){var e=new Error('No se ha podido cargar el audio de esta muestra. Prueba de nuevo dentro de un momento.');e.name=err.name;return e;}return err;}
 P.play=function(){
  var el=this,src=el.currentSrc||el.getAttribute('src')||'';
  var promesa=original.apply(el,arguments);
  if(!promesa||typeof promesa.catch!=='function')return promesa;
  return promesa.catch(function(err){
   if(err&&err.name==='NotSupportedError'&&!el.__mrProxy&&externa(src)){
    el.__mrProxy=true;el.src=proxy(el,src);try{el.load();}catch(_){}
    return original.call(el).catch(function(e2){throw amable(e2);});
   }
   throw amable(err);
  });
 };
})();
</script>
"""

TEMAS_CABECERA_HTML = r"""
<script>try{document.documentElement.dataset.tema=localStorage.getItem('mrTema')||'original';}catch(e){}</script>
<style id="mr-temas-css">
html[data-tema="neon"]{--t-fondo:radial-gradient(ellipse at top,#140a24 0,#05040a 60%);--t-cab:linear-gradient(110deg,#07050f,#120a22 60%,#07050f);--t-cab-texto:#fff;
 --t-tarjeta:#0b0a16;--t-borde:#00f0ff55;--t-acento:#ff2bd6;--t-acento-texto:#fff;--t-sombra:0 0 0 1px #00f0ff22,0 0 18px #00f0ff1f;--t-titulo:0 0 6px #ff2bd6,0 0 18px #ff2bd6aa}
html[data-tema="vaporwave"]{--t-fondo:linear-gradient(170deg,#1a0b2e,#2b0d3e 45%,#0d2b3e);--t-cab:linear-gradient(110deg,#ff71ce,#b967ff 50%,#01cdfe);--t-cab-texto:#fff;
 --t-tarjeta:#24113acc;--t-borde:#ff71ce55;--t-acento:#01cdfe;--t-acento-texto:#0b1630;--t-sombra:0 6px 20px #b967ff22;--t-titulo:3px 3px 0 #01cdfe99}
html[data-tema="vinilo"]{--t-fondo:radial-gradient(ellipse at top,#2a1d13 0,#15100b 60%);--t-cab:linear-gradient(110deg,#2a1a10,#6e4423 55%,#b9803a);--t-cab-texto:#fff6e8;
 --t-tarjeta:#211910;--t-borde:#e0a24a33;--t-acento:#e0a24a;--t-acento-texto:#2a1a10;--t-sombra:0 6px 18px #00000055;--t-titulo:none}
html[data-tema="oceano"]{--t-fondo:linear-gradient(170deg,#04121f,#062a3d 60%,#04121f);--t-cab:linear-gradient(110deg,#0b3d91,#0f7c9c 55%,#2ec4b6);--t-cab-texto:#fff;
 --t-tarjeta:#0b2233;--t-borde:#2ec4b633;--t-acento:#2ec4b6;--t-acento-texto:#04121f;--t-sombra:0 6px 18px #0000004d;--t-titulo:none}
html[data-tema="grafito"]{--t-fondo:#121316;--t-cab:#1b1d22;--t-cab-texto:#f2f4f8;
 --t-tarjeta:#1a1c21;--t-borde:#ffffff17;--t-acento:#8ab4ff;--t-acento-texto:#0f1420;--t-sombra:none;--t-titulo:none}
html[data-tema]:not([data-tema="original"]){--panel:var(--t-tarjeta)!important;--borde:var(--t-borde)!important}
html[data-tema]:not([data-tema="original"]) body{background:var(--t-fondo)!important;background-attachment:fixed!important}
html[data-tema]:not([data-tema="original"]) header{background:var(--t-cab)!important;color:var(--t-cab-texto)!important;border-bottom:1px solid var(--t-borde)!important}
html[data-tema]:not([data-tema="original"]) header :is(h1,h2,p,div,span,small){color:inherit!important}
html[data-tema]:not([data-tema="original"]) header h1{text-shadow:var(--t-titulo)!important}
html[data-tema]:not([data-tema="original"]) nav a{border:1px solid var(--t-borde)!important}
html[data-tema]:not([data-tema="original"]) nav a.activo{background:var(--t-acento)!important;color:var(--t-acento-texto)!important;border-color:var(--t-acento)!important}
html[data-tema]:not([data-tema="original"]) :is(.tarjeta,article.cancion,.cancion,.fila-cancion,.pista,.publicacion-mejor,.mr-cancion-guardada,.programa,.controles,.panel-ajustes,.caja-mediahuman,.caja-musica,.modal-info-musical-panel,.mr-mas-menu,.modal-contenido,.caja-modal),
html[data-tema]:not([data-tema="original"]) :is(.artista,.publicacion):not(.tarjeta *):not(.fila-cancion *):not(.cancion *){
 background:var(--t-tarjeta)!important;border-color:var(--t-borde)!important;box-shadow:var(--t-sombra)!important}
html[data-tema]:not([data-tema="original"]) :is(.portada-disco,.portada-alternativa){background:linear-gradient(135deg,var(--t-tarjeta),var(--t-acento))!important}
html[data-tema]:not([data-tema="original"]) :is(input,select){border-color:var(--t-borde)!important}
html[data-tema="neon"] :is(.tarjeta,article.cancion,.cancion,.fila-cancion,.pista,.publicacion-mejor,.mr-cancion-guardada):hover{box-shadow:0 0 0 1px #ff2bd6aa,0 0 22px #ff2bd655!important}
html[data-tema="neon"] nav a.activo{box-shadow:0 0 12px #ff2bd6aa!important}
html[data-tema="neon"] :is(.mr-voto,.mr-b30,.mr-descarga,.mr-youtube,.guardar-btn,.mr-agregar,.boton-mediahuman,.boton-youtube,.boton-descarga-radar,.descarga,.youtube,.b30,.boton-30):is(button,a){box-shadow:0 0 10px currentColor!important}
html[data-tema="grafito"] *{text-shadow:none}
</style>
"""

TEMAS_SELECTOR_HTML = (r"""
<style id="mr-temas-selector-css">
.mr-temas{margin-top:14px;padding-top:12px;border-top:1px solid #ffffff22}
.mr-temas-titulo{font-weight:700;margin:0 0 8px}
.mr-temas-lista{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.mr-tema{display:flex;flex-direction:column;align-items:stretch;gap:5px;padding:6px;border-radius:12px;border:1px solid #ffffff30;background:#ffffff0d;color:inherit;font:inherit;font-size:12px;font-weight:600;cursor:pointer}
.mr-tema i{display:block;height:26px;border-radius:8px}
.mr-tema[aria-pressed="true"]{border:2px solid #fff;padding:5px}
.mr-tema:focus-visible{outline:2px solid #fff;outline-offset:2px}
</style>
<script id="mr-temas-selector-js">
(function(){
 const TEMAS=""" + json.dumps([[c, n, g] for c, n, g in _TEMAS], ensure_ascii=False) + r""";
 function actual(){try{return localStorage.getItem('mrTema')||'original';}catch(e){return 'original';}}
 function poner(clave){
  document.documentElement.dataset.tema=clave;
  try{localStorage.setItem('mrTema',clave);}catch(e){}
  document.querySelectorAll('.mr-tema').forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.tema===clave));});
 }
 function montar(){
  const panel=document.getElementById('panel-ajustes');
  if(!panel||panel.querySelector('.mr-temas'))return;
  const caja=document.createElement('div');caja.className='mr-temas';caja.setAttribute('role','group');caja.setAttribute('aria-label','Estilo visual');
  const t=document.createElement('p');t.className='mr-temas-titulo';t.textContent='🎨 Estilo visual';caja.appendChild(t);
  const lista=document.createElement('div');lista.className='mr-temas-lista';
  TEMAS.forEach(function(x){
   const b=document.createElement('button');b.type='button';b.className='mr-tema';b.dataset.tema=x[0];
   const m=document.createElement('i');m.style.background=x[2];m.setAttribute('aria-hidden','true');
   b.appendChild(m);b.appendChild(document.createTextNode(x[1]));
   b.addEventListener('click',function(e){e.stopPropagation();poner(x[0]);});
   lista.appendChild(b);
  });
  caja.appendChild(lista);
  const n=document.createElement('p');n.textContent='Se aplica a toda la web en este dispositivo.';n.style.margin='8px 0 0';n.style.fontSize='12px';n.style.opacity='.8';caja.appendChild(n);
  panel.appendChild(caja);
  poner(actual());
 }
 montar();
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',montar);
})();
</script>
""")


# Pestañas «Letras» y «Oficial» en las ventanas de descargar / elegir versión de YouTube.
PESTANAS_VIDEOS_HTML = """
<style id="mr-pestanas-videos-css">
.mr-pv-barra{display:flex;gap:8px;margin:4px 0 12px;flex-wrap:wrap}
.mr-pv-tab{flex:1 1 0;min-width:120px;padding:10px 14px;border-radius:12px;border:1px solid #ffffff40;background:#ffffff12;color:inherit;font:inherit;font-weight:700;cursor:pointer}
.mr-pv-tab[aria-selected="true"]{background:linear-gradient(135deg,#7867ff,#d43e8f);border-color:#ffffff80;color:#fff}
.mr-pv-tab:focus-visible{outline:2px solid #fff;outline-offset:2px}
.mr-pv-panel{display:flex;flex-direction:column;gap:8px}
.mr-pv-panel[hidden]{display:none!important}
.mr-pv-vacio{opacity:.8;padding:8px 2px}
</style>
<script id="mr-pestanas-videos-js">
/* Reparte los vídeos en dos pestañas. Devuelve la lista a pintar y en qué panel va cada uno. */
window.mrPestanasVideos=function(contenedor,d){
 const letras=Array.isArray(d&&d.letras)?d.letras:null,oficiales=Array.isArray(d&&d.oficiales)?d.oficiales:null;
 if(!contenedor||!letras||!oficiales||(!letras.length&&!oficiales.length)){return {lista:(d&&d.resultados)||[],panel:function(){return contenedor;}};}
 const barra=document.createElement('div');barra.className='mr-pv-barra';barra.setAttribute('role','tablist');
 const paneles=[],pestanas=[];
 [['📝 Letras',letras,'No hay vídeos con letra para esta canción. Mira en «Oficial».'],['⭐ Oficial',oficiales,'No hay vídeos oficiales para esta canción. Mira en «Letras».']].forEach(function(def,i){
  const t=document.createElement('button');t.type='button';t.className='mr-pv-tab';t.setAttribute('role','tab');
  t.textContent=def[0]+' ('+def[1].length+')';
  const p=document.createElement('div');p.className='mr-pv-panel';p.setAttribute('role','tabpanel');
  if(!def[1].length){const v=document.createElement('div');v.className='mr-pv-vacio';v.textContent=def[2];p.appendChild(v);}
  t.addEventListener('click',function(){activar(i);});
  pestanas.push(t);paneles.push(p);barra.appendChild(t);
 });
 function activar(i){pestanas.forEach(function(t,j){t.setAttribute('aria-selected',String(i===j));t.tabIndex=i===j?0:-1;});paneles.forEach(function(p,j){p.hidden=i!==j;});}
 barra.addEventListener('keydown',function(e){if(e.key!=='ArrowRight'&&e.key!=='ArrowLeft')return;const i=pestanas.indexOf(document.activeElement);if(i<0)return;const n=(i+1)%2;activar(n);pestanas[n].focus();e.preventDefault();});
 contenedor.append(barra,paneles[0],paneles[1]);
 activar(letras.length?0:1);
 const lista=letras.map(function(v){return {v:v,p:paneles[0]};}).concat(oficiales.map(function(v){return {v:v,p:paneles[1]};}));
 const destino=new Map();
 return {lista:lista.map(function(x){const copia=Object.assign({},x.v);destino.set(copia,x.p);return copia;}),panel:function(v){return destino.get(v)||contenedor;}};
};
</script>
"""


ICONOS_UNIFICADOS_HTML = r"""
<style id="mr-iconos-unificados-css">
/* Todos los botones de acción comparten forma, tamaño y estilo de icono. */
html body :is(.boton-30,.boton-muestra,.b30,.mr-b30,.boton-mediahuman,.boton-descarga-radar,.descarga,.mr-descarga,.boton-youtube,.youtube,.mr-youtube,.boton-wikipedia,.wiki-icon,.wiki,.info-btn,.mr-agregar,.guardar-btn,.mr-quitar):is(button,a){
  box-sizing:border-box!important;height:42px!important;min-height:42px!important;border-radius:12px!important;
  align-items:center!important;justify-content:center!important;gap:6px!important;line-height:1!important;
  font-size:14px!important;font-weight:800!important;margin-top:0!important;margin-bottom:0!important;
  vertical-align:middle!important;
}
html body :is(.boton-mediahuman,.boton-descarga-radar,.descarga,.mr-descarga,.boton-youtube,.youtube,.mr-youtube,.boton-wikipedia,.wiki-icon,.wiki,.info-btn,.mr-agregar,.guardar-btn,.mr-quitar):is(button,a){
  width:42px!important;min-width:42px!important;max-width:42px!important;padding:0!important;
}
html body :is(.boton-30,.boton-muestra,.b30,.mr-b30):is(button,a){padding:0 12px!important}
html body :is(.boton-30,.boton-muestra,.b30,.mr-b30,.boton-mediahuman,.boton-descarga-radar,.descarga,.mr-descarga,.boton-youtube,.youtube,.mr-youtube,.boton-wikipedia,.wiki-icon,.wiki,.info-btn,.mr-agregar,.guardar-btn,.mr-quitar) svg{
  width:20px!important;height:20px!important;flex:none!important;display:block!important;
}
/* Información: círculo morado como en el resto, pero del mismo tamaño que los demás */
html body :is(.boton-wikipedia,.wiki-icon,.wiki,.info-btn):is(button,a){
  background:linear-gradient(135deg,#9b6bff,#6a35b5)!important;border:1px solid #ffffff70!important;color:#fff!important;margin-left:8px!important;
  box-shadow:0 4px 12px #6a35b544,inset 0 1px 0 #ffffff35!important;
}
/* Guardar / quitar */
html body :is(.mr-agregar,.guardar-btn,.mr-quitar):is(button,a){
  background:linear-gradient(135deg,#3b82f6,#1d4ed8)!important;border:1px solid #9cc2ff!important;color:#fff!important;margin-left:6px!important;
  box-shadow:0 4px 12px #1d4ed844,inset 0 1px 0 #ffffff35!important;
}
html body :is(.mr-agregar,.guardar-btn):is(button,a)[data-mr-estado="si"]{background:linear-gradient(135deg,#168653,#20ad70)!important;border-color:#69e5a4!important}
html body :is(.mr-quitar):is(button,a){background:linear-gradient(135deg,#59627a,#3b4256)!important;border-color:#b9c0d4!important}
html body .mr-agregar:not(.mr-visible),html body .guardar-btn:not(.mr-visible){display:none!important}
html body[data-wikipedia-off="1"] :is(.boton-wikipedia,.wiki-icon,.wiki,.info-btn){display:none!important}
/* Sitios donde los iconos van en rejilla: cabe uno más ancho */
html body .acciones-radar,html body .acciones-cancion{grid-template-columns:42px 42px 42px!important;min-width:132px!important}
html body .acciones-pista{grid-template-columns:82px 42px 42px 42px 42px!important;grid-template-rows:42px!important;min-width:300px!important}
html body .mr-cancion-guardada .mr-acciones{gap:7px!important}
/* Insignia «ya la tienes» */
.mr-ya-tengo{display:inline-flex;align-items:center;gap:5px;margin-left:10px;padding:3px 10px 3px 8px;border-radius:999px;background:#0f3a28;border:1px solid #3ddc84;color:#8bf5b9;font-size:12px;font-weight:800;vertical-align:middle;white-space:nowrap}
.mr-ya-tengo svg{flex:none;color:#3ddc84}
</style>
<script id="mr-iconos-unificados-js">
(function(){
 const S=(p)=>'<svg data-mr="1" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'+p+'</svg>';
 const ICONOS={
  play:S('<path d="M8 5.5v13l10-6.5z" fill="currentColor" stroke="none"/>'),
  download:S('<path d="M12 3.5v11M7 10l5 5 5-5M4.5 18v2.5h15V18"/>'),
  youtube:S('<rect x="2.5" y="5.5" width="19" height="13" rx="4"/><path d="M10 9.3v5.4l4.8-2.7z" fill="currentColor" stroke="none"/>'),
  info:S('<circle cx="12" cy="12" r="9"/><path d="M12 11v5.2"/><circle cx="12" cy="7.9" r="1.1" fill="currentColor" stroke="none"/>'),
  plus:S('<path d="M12 20l-7.5-7.43a5 5 0 1 1 7.5-6.56a5 5 0 0 1 8.2 5.4"/><path d="M15.5 18.5h6M18.5 15.5v6"/>'),
  check:S('<path d="M12 20l-7.5-7.43a5 5 0 1 1 7.5-6.56a5 5 0 1 1 7.5 6.56" fill="currentColor"/>'),
  minus:S('<path d="M5 12h14"/>')
 };
 const SEL='.boton-30,.boton-muestra,.b30,.mr-b30,.boton-mediahuman,.boton-descarga-radar,.descarga,.mr-descarga,.boton-youtube,.youtube,.mr-youtube,.boton-wikipedia,.wiki-icon,.wiki,.info-btn,.mr-agregar,.guardar-btn,.mr-quitar';
 const glifo=b=>(b.textContent||'').replace(/\s+/g,' ').trim();
 const nuestro=b=>!!b.querySelector('svg[data-mr]');
 function iconizar(b){
  const c=b.classList,g=glifo(b);
  if(c.contains('boton-wikipedia')||c.contains('wiki-icon')||c.contains('wiki')||c.contains('info-btn')){
   if(!nuestro(b)&&['I','G','i','ℹ','ⓘ'].includes(g))b.innerHTML=ICONOS.info;return;}
  if(c.contains('mr-agregar')||c.contains('guardar-btn')){
   if(g==='+'){b.innerHTML=ICONOS.plus;b.dataset.mrEstado='no';}
   else if(g==='✓'){b.innerHTML=ICONOS.check;b.dataset.mrEstado='si';}
   return;}
  if(c.contains('mr-quitar')){if(g==='−'||g==='-')b.innerHTML=ICONOS.minus;return;}
  if(c.contains('boton-youtube')||c.contains('youtube')||c.contains('mr-youtube')){
   if(!nuestro(b)&&(g===''||g==='Y'||g==='▶'))b.innerHTML=ICONOS.youtube;return;}
  if(c.contains('boton-mediahuman')||c.contains('descarga')||c.contains('mr-descarga')||c.contains('boton-descarga-radar')){
   if(!nuestro(b)&&(g===''||g==='⬇'||g==='↓'||g==='⇩'))b.innerHTML=ICONOS.download;return;}
  if(c.contains('boton-30')||c.contains('boton-muestra')||c.contains('b30')||c.contains('mr-b30')){
   if(!nuestro(b)&&(g===''||/^(▶\s*)?30(\s*s)?$/i.test(g)))b.innerHTML=ICONOS.play+'<span>30 s</span>';return;}
 }
 let pendiente=false;
 function pasar(){pendiente=false;document.querySelectorAll(SEL).forEach(iconizar);}
 new MutationObserver(function(){if(!pendiente){pendiente=true;requestAnimationFrame(pasar);}}).observe(document.documentElement,{childList:true,subtree:true});
 pasar();
})();
</script>
<style id="mr-extras-css">
.mr-artista-deezer{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:2px 0 10px;font-size:13px;color:#cdbbf0}
.mr-artista-cambiar{border:1px solid #ffffff55;background:#ffffff14;color:#fff;border-radius:999px;padding:5px 12px;font-size:12px;font-weight:700;cursor:pointer}
.mr-artista-candidatos{flex:1 0 100%;display:grid;gap:8px}
.mr-cand-msg{font-size:12px;color:#cdbbf0}
.mr-cand{display:grid;gap:3px;text-align:left;border:1px solid #ffffff40;background:#ffffff10;color:#fff;border-radius:12px;padding:9px 12px;cursor:pointer}
.mr-cand small{color:#cdbbf0;font-weight:400}
.mr-cand:hover{background:#ffffff22}
.mr-cand-actual{border-color:#3ddc84;background:#0f3a2833}
.mr-cand-auto{text-align:center;color:#cdbbf0}
.mr-exportar{display:inline-flex;margin:0 0 10px;padding:6px 12px;border-radius:999px;border:1px solid #ffffff55;color:#fff;background:#ffffff14;font-size:12px;font-weight:700;text-decoration:none}
#mr-aviso-lento{position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:99999;max-width:92vw;padding:10px 16px;border-radius:12px;background:#2a1b4d;border:1px solid #9b6bff;color:#fff;font-size:13px;box-shadow:0 8px 24px #0008;text-align:center}
#mr-aviso-lento[hidden]{display:none}

/* ===== Retoque visual general ===== */
html{scroll-behavior:smooth}
body{-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
::selection{background:#9b6bff88;color:#fff}
*{scrollbar-width:thin;scrollbar-color:#ffffff40 transparent}
html body :is(.pista,.cancion,.fila-cancion,.publicacion-mejor,.tarjeta){transition:border-color .18s ease,box-shadow .18s ease,background-color .18s ease}
html body :is(.pista,.cancion,.fila-cancion,.publicacion-mejor):hover{border-color:#ffffff42!important;box-shadow:0 8px 22px #0006}
html body :is(button,nav a){transition:filter .15s ease,transform .15s ease,box-shadow .15s ease,background-color .15s ease}
html body button:not(:disabled):active{transform:scale(.97)}
html body :is(button,a,input,select,textarea):focus-visible{outline:2px solid #fff;outline-offset:2px}
.mr-pos{display:inline-flex;align-items:center;justify-content:center;min-width:26px;height:26px;margin-right:9px;padding:0 7px;border-radius:999px;background:linear-gradient(135deg,#8a4dff,#5b2fc4);color:#fff;font-size:12px;font-weight:900;vertical-align:middle;box-shadow:0 2px 8px #0005}
.mr-pos-top{background:linear-gradient(135deg,#ffcf4d,#ff8a2b);color:#2a1700}
.mr-minimizar{display:flex;align-items:center;gap:6px;margin:14px auto 4px;padding:9px 20px;border-radius:999px;border:1px solid #ffffff48;background:#ffffff14;color:#fff;font-size:13px;font-weight:800;cursor:pointer}
.mr-minimizar:hover{background:#ffffff28}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
@media (max-width:560px){html body .acciones-pista{min-width:0!important;grid-template-columns:82px repeat(4,minmax(0,1fr))!important}}
/* ===== Móvil ===== */
html{-webkit-text-size-adjust:100%}
@media (max-width:700px){
 html body nav{flex-wrap:nowrap!important;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;gap:8px!important;padding-left:4%!important;padding-right:4%!important}
 html body nav::-webkit-scrollbar{display:none}
 html body nav a{flex:none!important;white-space:nowrap!important;padding:11px 15px!important}
}
@media (max-width:560px){
 html body .pista{grid-template-columns:minmax(0,1fr)!important;gap:8px!important}
 html body .pista .acciones-pista{width:100%!important;min-width:0!important;justify-self:stretch!important}
 html body .acciones-pista > :not(.boton-30){justify-self:center}
 html body .pista-titulo{overflow-wrap:anywhere}
 .mr-artista-deezer{font-size:12px}
}
/* ===== Ocultar lo que ya tengo / votos ===== */
.mr-oculta-tengo{display:none!important}
#mr-barra-tengo{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:10px 4% 0}
.mr-ocultar-tengo{border:1px solid #ffffff55;background:#ffffff14;color:#fff;border-radius:999px;padding:8px 16px;font-size:13px;font-weight:800;cursor:pointer}
.mr-ocultar-tengo[aria-pressed="true"]{background:linear-gradient(135deg,#168653,#20ad70);border-color:#69e5a4}
.mr-ocultar-cuenta{font-size:12px;color:#cdbbf0}
.boton-falta{margin-left:8px;border:1px solid #ffffff55;background:linear-gradient(135deg,#168653,#20ad70);color:#fff;border-radius:999px;padding:8px 16px;font-size:13px;font-weight:800;cursor:pointer}
.boton-falta:disabled{opacity:.7;cursor:wait}
.mr-voto{width:42px;height:42px;border-radius:12px;border:1px solid #ffffff55;background:#ffffff14;font-size:18px;line-height:1;cursor:pointer;padding:0;display:inline-flex;align-items:center;justify-content:center;margin-left:6px}
.mr-voto-si.activo{background:linear-gradient(135deg,#168653,#20ad70);border-color:#69e5a4}
.mr-voto:disabled{opacity:.6;cursor:wait}
.mr-voto{color:#fff}.mr-voto svg{width:20px;height:20px;display:block;flex:none}
.mr-descartada-nota{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:6px 0;padding:10px 14px;border-radius:12px;border:1px dashed #ffffff55;color:#cdbbf0;font-size:13px}
.mr-descartada-nota button{border:1px solid #ffffff55;background:#ffffff14;color:#fff;border-radius:999px;padding:5px 12px;font-weight:700;cursor:pointer}
.mr-generar-abajo{display:flex;justify-content:center;margin:20px 0 8px}
.mr-generar-abajo[hidden]{display:none}
.mr-generar-abajo button{min-width:min(320px,100%)}
/* ===== Reproductor de la muestra: debajo de cada canción ===== */
.mr-rep-inline{grid-column:1 / -1;flex:1 1 100%;width:100%;box-sizing:border-box;display:flex;align-items:center;gap:10px;margin-top:10px;padding:8px 12px;border-radius:14px;background:#ffffff12;border:1px solid #ffffff30}
.mr-rep-inline[hidden]{display:none}
.mr-rep-play,.mr-rep-cerrar{flex:none;width:40px;height:40px;border-radius:50%;border:1px solid #ffffff55;color:#fff;display:inline-flex;align-items:center;justify-content:center;cursor:pointer;padding:0}
.mr-rep-play{background:linear-gradient(135deg,#ff4fa3,#8a4dff)}
.mr-rep-cerrar{background:#ffffff18;font-size:16px}
.mr-rep-play svg{width:18px;height:18px}
.mr-rep-barra{flex:1 1 120px;min-width:70px;accent-color:#b58aff;cursor:pointer}
.mr-rep-tiempo{flex:none;font-size:12px;color:#cdbbf0;font-variant-numeric:tabular-nums;min-width:74px;text-align:right}
.mr-rep-suelto{position:fixed;left:50%;bottom:12px;transform:translateX(-50%);z-index:99998;width:min(520px,calc(100vw - 20px))}
.mr-muestra-linea{grid-column:1 / -1;flex:1 1 100%;width:100%;box-sizing:border-box;display:flex;align-items:center;flex-wrap:wrap;gap:10px;margin-top:10px;padding:8px 12px;border-radius:14px;background:#ffffff12;border:1px solid #ffffff30}
.mr-muestra-linea audio{flex:1 1 220px;min-width:0;height:40px}
.mr-muestra-nota{flex:1 1 100%;font-size:12px;color:#f0c878}
.mr-muestra-nota a{color:#cdbbf0}
.mr-muestra-error{color:#ffb4b4;font-size:13px}
.mr-muestra-suelta{position:fixed;left:50%;bottom:12px;transform:translateX(-50%);z-index:99998;width:min(520px,calc(100vw - 20px));background:#1b1530}
/* ===== Carátula tocable ===== */
.mr-cover-tocable{position:relative;cursor:pointer}
.mr-cover-tocable img{cursor:pointer}
.mr-cover-play{position:absolute;right:8px;bottom:8px;width:34px;height:34px;border-radius:50%;background:rgba(20,13,42,.78);border:1px solid #ffffffa0;color:#fff;display:flex;align-items:center;justify-content:center;font-size:14px;line-height:1;pointer-events:none;box-shadow:0 3px 10px #0007}
.mr-cover-tocable:hover .mr-cover-play,.mr-cover-tocable:focus-visible .mr-cover-play{background:linear-gradient(135deg,#ff4fa3,#8a4dff)}
html body button.mr-30-oculto.mr-30-oculto{display:none!important}
/* Recomendaciones y Guardadas: todos los iconos siempre a la vista */
html body :is(article.cancion,article.mr-cancion-guardada) :is(.acciones,.mr-acciones){opacity:1!important;visibility:visible!important}
/* ===== Álbum desplegable (portada) ===== */
.boton-album-canciones{display:inline-flex;align-items:center;gap:6px;margin-top:12px;padding:9px 14px;border-radius:12px;border:1px solid #ffffff55;background:#ffffff14;color:#fff;font-size:13px;font-weight:800;cursor:pointer}
.boton-album-canciones:disabled{opacity:.7;cursor:wait}
.canciones-album{margin-top:12px;border-top:1px solid #ffffff22}
.canciones-album[hidden]{display:none}
.canciones-album .mensaje-album{padding:12px 0;color:#cdbbf0;font-size:13px}
html body .fila-album{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px 12px;align-items:center;padding:10px 4px;border-bottom:1px solid #ffffff18}
html body .fila-album .info{padding:0}
html body .fila-album .titulo{font-size:15px;margin:0 0 4px}
html body .fila-album .acciones-radar{display:flex!important;flex-wrap:wrap;gap:7px;width:auto;min-width:0;margin-top:0}
html body .fila-album .acciones-radar .boton-muestra{width:91px;min-width:91px}
html body .fila-album .reproductor-muestra{grid-column:1 / -1}
.mr-num{display:inline-flex;align-items:center;justify-content:center;min-width:22px;height:22px;margin-right:8px;border-radius:999px;background:#ffffff1c;font-size:11px;font-weight:800;color:#dedaf8}
@media (max-width:560px){html body .fila-album{grid-template-columns:minmax(0,1fr)}}
/* ===== Menos iconos: menú «⋯» ===== */
html body button.mr-mas-oculto.mr-mas-oculto{display:none!important}
.mr-mas-btn{width:42px;height:42px;border-radius:12px;border:1px solid #ffffff55;background:#ffffff18;color:#fff;display:inline-flex;align-items:center;justify-content:center;padding:0;cursor:pointer;margin-left:6px}
.mr-mas-btn svg{width:20px;height:20px;display:block}
.mr-mas-menu{position:fixed;z-index:99999;min-width:230px;padding:6px;border-radius:14px;background:#1b1530;border:1px solid #ffffff30;box-shadow:0 16px 40px #000b}
.mr-mas-item{display:flex;align-items:center;gap:12px;width:100%;padding:11px 12px;border:0;border-radius:10px;background:transparent;color:#fff;font-size:14px;font-weight:700;text-align:left;cursor:pointer}
.mr-mas-item:hover:not(:disabled){background:#ffffff1c}
.mr-mas-item:disabled{opacity:.45;cursor:not-allowed}
.mr-mas-item svg{width:20px;height:20px;flex:none}
/* ===== Lo que me falta ===== */
.botones-ranking .boton-faltan{display:none;border:1px solid #69e5a4;background:linear-gradient(100deg,#168653,#20ad70);color:#fff;border-radius:12px;padding:9px 14px;font-weight:800;cursor:pointer}
.modo-falta .botones-ranking .boton-faltan{display:inline-flex;align-items:center}
.boton-falta.activa{background:linear-gradient(135deg,#59627a,#3b4256)}
/* ===== Pestaña Guardadas ===== */
#tab-recomendaciones{display:none!important}
/* ===== Iconos: todos con la misma forma, el mismo tamaño y la misma separación ===== */
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones){
  display:flex!important;flex-wrap:wrap;align-items:center;justify-content:flex-start;gap:8px!important;
  grid-template-columns:none!important;min-width:0!important;width:auto;margin-top:10px}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(button,a){
  box-sizing:border-box!important;flex:0 0 42px!important;width:42px!important;min-width:42px!important;max-width:42px!important;
  height:42px!important;min-height:42px!important;margin:0!important;padding:0!important;border-radius:12px!important;
  align-items:center;justify-content:center;grid-column:auto!important;order:9}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(.boton-30,.boton-muestra,.b30,.mr-b30) span{display:none!important}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(.boton-30,.boton-muestra,.b30,.mr-b30){order:1}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(.boton-mediahuman,.boton-descarga-radar,.descarga,.mr-descarga){order:2}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(.boton-youtube,.youtube,.mr-youtube){order:3}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(.mr-agregar,.guardar-btn){order:4}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(.boton-wikipedia,.wiki-icon,.wiki,.info-btn){order:5}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(.mr-voto-si){order:4}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(.mr-voto-no){order:6}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(.mr-mas-btn){order:7}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(.mr-quitar){order:8}
html body :is(.acciones-radar,.acciones-pista,.acciones-publicacion,.acciones-cancion,.acciones,.mr-acciones) > :is(button,a) svg{width:20px!important;height:20px!important;flex:none}
/* El icono de información junto al título: mismo tamaño y forma, separado del texto */
html body :is(.titulo,.pista-titulo,.titulo-cancion,.mr-titulo) .wiki-icon{width:42px!important;height:42px!important;min-width:42px!important;border-radius:12px!important;margin-left:10px!important;vertical-align:middle}
</style>
<script id="mr-extras-js">
(function(){
 /* 1) Aviso cuando el servidor tarda (Render gratuito se «duerme» y tarda en despertar) */
 let lentas=0,aviso=null;
 function mostrar(){if(!aviso){aviso=document.createElement('div');aviso.id='mr-aviso-lento';aviso.textContent='⏳ Esto puede tardar unos segundos: el servidor está arrancando o consultando fuentes musicales…';document.body.appendChild(aviso);}aviso.hidden=false;}
 function ocultar(){if(aviso&&lentas<=0)aviso.hidden=true;}
 const original=window.fetch.bind(window);
 window.fetch=function(entrada,opciones){
  const url=typeof entrada==='string'?entrada:((entrada&&entrada.url)||'');
  if(url.indexOf('/api/')===-1||url.indexOf('/api/recomendaciones/guardadas')!==-1)return original(entrada,opciones);
  let marcado=false;const t=setTimeout(function(){marcado=true;lentas++;mostrar();},6000);
  const fin=function(){clearTimeout(t);if(marcado){marcado=false;lentas--;ocultar();}};
  const p=original(entrada,opciones);p.then(fin,fin);return p;
 };
 /* 2) Check verde «Ya la tienes» también fuera de Cantantes */
 const EXCLUIR=['/mi-musica','/mimusica','/login'];
 if(!EXCLUIR.some(function(p){return location.pathname.indexOf(p)===0;})){
  const memo=new Map();let espera=null;
  const SELT='.tarjeta,.pista,.fila-cancion,.publicacion-mejor,.cancion,.mr-cancion-guardada';
  function leer(n){
   const w=n.querySelector('[data-wiki-tipo="cancion"]'),info=n.querySelector('[data-resumen-tipo="cancion"]');
   const titulo=n.dataset.titulo||(w&&w.dataset.wikiNombre)||(info&&info.dataset.resumenNombre)||((n.querySelector('.pista-titulo,.titulo-cancion,.titulo')||{}).textContent||'').trim();
   const meta=((n.querySelector('.pista-meta,.meta')||{}).textContent)||'',partes=meta.split(' · ');
   const bruto=n.dataset.artista||(w&&w.dataset.wikiArtista)||(info&&info.dataset.resumenArtista)||((n.querySelector('.artista-cancion,.artista,.mr-artista')||{}).textContent||'').trim()||(partes.length>1?partes[1]:partes[0])||'';
   return {titulo:String(titulo).replace(/^[+ℹ]\s*/,'').trim(),artista:String(bruto).replace(/[ℹ]+$/,'').trim()};
  }
  function insignia(){const s=document.createElement('span');s.className='mr-ya-tengo';s.title='Esta canción ya está en Mi música';s.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Ya la tienes</span>';return s;}
  function poner(n){const c=n.querySelector('.pista-titulo,.titulo-cancion,.titulo,.mr-titulo');if(!c)return;const d=c.parentElement||c;if(!d.querySelector('.mr-ya-tengo'))d.appendChild(insignia());}
  async function revisar(){
   const pend=[];
   document.querySelectorAll(SELT).forEach(function(n){
    if(n.querySelector('.mr-ya-tengo')||n.dataset.mrRev==='1')return;
    const c=leer(n);if(!c.titulo||!c.artista)return;
    const k=(c.artista+'|'+c.titulo).toLowerCase();
    if(memo.has(k)){if(memo.get(k))poner(n);n.dataset.mrRev='1';return;}
    pend.push({n:n,c:c,k:k});
   });
   if(!pend.length)return;
   const unicos=Array.from(new Map(pend.map(function(p){return [p.k,p.c];})).entries()).slice(0,150);
   try{
    const r=await fetch('/api/ya-tengo',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({canciones:unicos.map(function(e){return {titulo:e[1].titulo,artista:e[1].artista};})})});
    if(!r.ok)return;const d=await r.json();
    unicos.forEach(function(e,i){memo.set(e[0],!!((d.resultados||[])[i]));});
    pend.forEach(function(p){if(memo.has(p.k)){if(memo.get(p.k))poner(p.n);p.n.dataset.mrRev='1';}});
   }catch(_){}
  }
  new MutationObserver(function(){clearTimeout(espera);espera=setTimeout(revisar,900);}).observe(document.body,{childList:true,subtree:true});
  revisar();
 }

 /* 4) Reproductor de la muestra de 30 s: aparece justo debajo de la canción */
 (function(){
  const SEL30='.boton-30,.boton-muestra,.b30,.mr-b30';
  const TARJ='article.cancion,article.mr-cancion-guardada,.pista,.fila-cancion,.publicacion-mejor,.tarjeta,.cancion,.item-cancion';
  const PLAY='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10-6.5z" fill="currentColor"/></svg>';
  const PAUSE='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5h3.6v14H7zM13.4 5H17v14h-3.6z" fill="currentColor"/></svg>';
  let ultimo=null,actual=null,caja=null,q={};
  document.addEventListener('click',function(e){
   const b=e.target.closest&&e.target.closest(SEL30);if(!b)return;
   ultimo={t:Date.now(),boton:b,nodo:b.closest(TARJ)};
  },true);
  function fmt(s){s=Math.max(0,Math.floor(s||0));return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');}
  function crear(){
   caja=document.createElement('div');caja.className='mr-rep-inline';caja.setAttribute('role','group');caja.setAttribute('aria-label','Reproductor de la muestra de 30 segundos');
   caja.innerHTML='<button type="button" class="mr-rep-play" aria-label="Pausar o reanudar"></button><input class="mr-rep-barra" type="range" min="0" max="1000" value="0" aria-label="Progreso de la muestra"><span class="mr-rep-tiempo">0:00 / 0:30</span><button type="button" class="mr-rep-cerrar" aria-label="Cerrar reproductor" title="Cerrar">✕</button>';
   q={play:caja.querySelector('.mr-rep-play'),rango:caja.querySelector('.mr-rep-barra'),tiempo:caja.querySelector('.mr-rep-tiempo'),cerrar:caja.querySelector('.mr-rep-cerrar')};
   q.play.addEventListener('click',function(){if(!actual)return;if(actual.paused){actual.play();}else{actual.pause();}});
   q.rango.addEventListener('input',function(){if(!actual)return;const d=isFinite(actual.duration)&&actual.duration>0?actual.duration:30;actual.currentTime=q.rango.value/1000*d;});
   q.cerrar.addEventListener('click',cerrar);
  }
  function colocar(){
   const i=(ultimo&&Date.now()-ultimo.t<20000)?ultimo:null;
   caja.classList.remove('mr-rep-suelto');
   if(i&&i.nodo&&i.nodo.isConnected){i.nodo.appendChild(caja);}
   else if(i&&i.boton&&i.boton.isConnected){(i.boton.closest('.acciones,.acciones-pista,.acciones-publicacion,.acciones-radar,.acciones-cancion,.mr-acciones')||i.boton.parentElement).insertAdjacentElement('afterend',caja);}
   else{document.body.appendChild(caja);caja.classList.add('mr-rep-suelto');}
  }
  function pintar(){
   if(!actual||!caja)return;
   const d=isFinite(actual.duration)&&actual.duration>0?actual.duration:30;
   q.rango.value=Math.min(1000,Math.round(actual.currentTime/d*1000));
   q.tiempo.textContent=fmt(actual.currentTime)+' / '+fmt(d);
   q.play.innerHTML=actual.paused?PLAY:PAUSE;
   q.play.setAttribute('aria-label',actual.paused?'Reanudar':'Pausar');
  }
  function alTerminar(){pintar();const a=actual;setTimeout(function(){if(actual===a&&a.paused)cerrar();},4000);}
  const EVENTOS=['timeupdate','play','pause','loadedmetadata'];
  function desligar(){if(!actual)return;EVENTOS.forEach(function(ev){actual.removeEventListener(ev,pintar);});actual.removeEventListener('ended',alTerminar);actual=null;}
  function ligar(a){
   if(!caja)crear();
   if(actual===a){pintar();return;}
   desligar();actual=a;colocar();
   EVENTOS.forEach(function(ev){a.addEventListener(ev,pintar);});a.addEventListener('ended',alTerminar);
   pintar();
  }
  function cerrar(){
   if(actual){try{actual.pause();actual.currentTime=0;}catch(_){}}
   desligar();if(caja)caja.remove();
  }
  const original=HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play=function(){
   const r=original.apply(this,arguments);
   try{
    if(this instanceof HTMLAudioElement&&!this.controls){
     ligar(this);
     if(r&&r.catch){const a=this;r.catch(function(){if(actual===a)cerrar();});}
    }
   }catch(_){}
   return r;
  };
 })();
 /* 6) Interruptor «Ocultar lo que ya tengo» */
 (function(){
  const EXC=['/mi-musica','/mimusica','/login','/programas','/recomendaciones'];
  if(EXC.some(function(p){return location.pathname.indexOf(p)===0;}))return;
  const SONG='.pista,.fila-cancion,.publicacion-mejor,.cancion';
  let activo=false;try{activo=localStorage.getItem('mr_ocultar_tengo')==='1';}catch(_){}
  let boton=null,cuenta=null;
  function poner(v){activo=!!v;try{localStorage.setItem('mr_ocultar_tengo',activo?'1':'0');}catch(_){}aplicar();}
  function texto(el,v){if(el.textContent!==v)el.textContent=v;}
  function crear(){
   if(boton&&boton.isConnected)return;
   const nav=document.querySelector('nav');if(!nav)return;
   const barra=document.createElement('div');barra.id='mr-barra-tengo';
   boton=document.createElement('button');boton.type='button';boton.className='mr-ocultar-tengo';
   cuenta=document.createElement('span');cuenta.className='mr-ocultar-cuenta';
   barra.appendChild(boton);barra.appendChild(cuenta);nav.insertAdjacentElement('afterend',barra);
   boton.addEventListener('click',function(){poner(!activo);});
  }
  function aplicar(){
   crear();if(!boton)return;
   let ocultas=0;
   document.querySelectorAll(SONG).forEach(function(n){
    const ocultar=activo&&!n.querySelector(SONG)&&!!n.querySelector('.mr-ya-tengo');
    n.classList.toggle('mr-oculta-tengo',ocultar);if(ocultar)ocultas++;
   });
   boton.setAttribute('aria-pressed',activo?'true':'false');
   texto(boton,activo?'✓ Ocultando lo que ya tengo':'Ocultar lo que ya tengo');
   texto(cuenta,(activo&&ocultas)?(ocultas+' canciones ocultas'):'');
  }
  window.mrOcultarTengo=poner;
  let espera=null;
  new MutationObserver(function(){clearTimeout(espera);espera=setTimeout(aplicar,300);}).observe(document.body,{childList:true,subtree:true});
  aplicar();
 })();
 /* 7) «Me gusta» y «No me interesa» en Recomendaciones */
 (function(){
  if(location.pathname.indexOf('/recomendaciones')!==0)return;
  async function votar(titulo,artista,voto){
   try{
    const r=await fetch('/api/recomendaciones/votos',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({titulo:titulo,artista:artista,voto:voto})});
    return r.ok;
   }catch(_){return false;}
  }
  const ICO_VOTO={'👍':'<path d="M7 11v8a1 1 0 0 1-1 1h-2a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1h3a4 4 0 0 0 4-4v-1a2 2 0 0 1 4 0v5h3a2 2 0 0 1 2 2l-1 5a2 3 0 0 1-2 2h-7a3 3 0 0 1-3-3"/>','👎':'<path d="M7 13v-8a1 1 0 0 0-1-1h-2a1 1 0 0 0-1 1v7a1 1 0 0 0 1 1h3a4 4 0 0 1 4 4v1a2 2 0 0 0 4 0v-5h3a2 2 0 0 0 2-2l-1-5a2 3 0 0 0-2-2h-7a3 3 0 0 0-3 3"/>'};
  function boton(simbolo,clase,titulo){const b=document.createElement('button');b.type='button';b.className='mr-voto '+clase;b.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'+ICO_VOTO[simbolo]+'</svg>';b.title=titulo;b.setAttribute('aria-label',titulo);return b;}
  function preparar(art){
   if(art.dataset.mrVoto==='1'||!art.closest('#resultados'))return;
   const acciones=art.querySelector('.acciones'),titulo=art.dataset.titulo,artista=art.dataset.artista;
   if(!acciones||!titulo||!artista)return;
   art.dataset.mrVoto='1';
   const si=boton('👍','mr-voto-si','Me gusta: tendré en cuenta esta canción para recomendarte');
   si.setAttribute('aria-pressed','false');
   si.addEventListener('click',async function(){
    const activo=si.classList.contains('activo');
    si.disabled=true;
    if(await votar(titulo,artista,activo?0:1)){
     si.classList.toggle('activo',!activo);si.setAttribute('aria-pressed',String(!activo));
     si.title=!activo?'Te gusta (pulsa otra vez para quitarlo)':'Me gusta: tendré en cuenta esta canción para recomendarte';
     si.setAttribute('aria-label',si.title);
    }
    si.disabled=false;
   });
   acciones.appendChild(si);
   const no=boton('👎','mr-voto-no','No me interesa: no volverá a salir');
   no.addEventListener('click',async function(){
    no.disabled=true;
    if(await votar(titulo,artista,-1)){
     const nota=document.createElement('div');nota.className='mr-descartada-nota';
     const msg=document.createElement('span');msg.textContent='«'+titulo+'» descartada: no volverá a salir.';
     const deshacer=document.createElement('button');deshacer.type='button';deshacer.textContent='Deshacer';
     deshacer.addEventListener('click',async function(){deshacer.disabled=true;if(await votar(titulo,artista,0)){nota.remove();art.style.display='';}else{deshacer.disabled=false;}});
     nota.appendChild(msg);nota.appendChild(deshacer);
     art.style.display='none';art.insertAdjacentElement('beforebegin',nota);
    }
    no.disabled=false;
   });
   acciones.appendChild(no);
  }
  function revisar(){document.querySelectorAll('#resultados article.cancion').forEach(preparar);}
  let espera=null;
  new MutationObserver(function(){clearTimeout(espera);espera=setTimeout(revisar,200);}).observe(document.body,{childList:true,subtree:true});
  revisar();
 })();
 /* 8) El botón de buscar recomendaciones también debajo de los resultados */
 (function(){
  if(location.pathname.indexOf('/recomendaciones')!==0)return;
  const arriba=document.getElementById('otras'),res=document.getElementById('resultados');
  if(!arriba||!res)return;
  const caja=document.createElement('div');caja.className='mr-generar-abajo';caja.hidden=true;
  const b=document.createElement('button');b.type='button';b.className=arriba.className;
  caja.appendChild(b);res.insertAdjacentElement('afterend',caja);
  b.addEventListener('click',function(){
   arriba.click();
   try{res.scrollIntoView({behavior:'smooth',block:'start'});}catch(_){}
  });
  function sincronizar(){
   const hay=res.children.length>0&&res.offsetParent!==null;
   if(caja.hidden===hay)caja.hidden=!hay;
   if(b.textContent!==arriba.textContent)b.textContent=arriba.textContent;
   if(b.disabled!==arriba.disabled)b.disabled=arriba.disabled;
  }
  setInterval(sincronizar,500);sincronizar();
 })();
 /* 10) Menos iconos: lo secundario va en un menú «⋯» en cada canción */
 (function(){
  const CARDS='.pista,.fila-cancion,.publicacion-mejor';
  const ACC='.acciones,.acciones-pista,.acciones-publicacion,.acciones-radar,.acciones-cancion,.mr-acciones';
  const SVG=function(c){return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+c+'</svg>';};
  const SEC=[
   ['.boton-mediahuman,.boton-descarga-radar,.descarga,.mr-descarga','Descargar con MediaHuman','dl'],
   ['.boton-youtube,.youtube,.mr-youtube','Ver en YouTube','yt'],
   ['.boton-wikipedia,.wiki-icon,.wiki,.info-btn','Información de la canción','info'],
   ['.mr-voto-no','No me interesa','no']
  ];
  const ICO={
   dl:SVG('<path d="M12 3.5v11M7 10l5 5 5-5M4.5 18v2.5h15V18"/>'),
   yt:SVG('<rect x="2.5" y="5.5" width="19" height="13" rx="4"/><path d="M10 9.3v5.4l4.8-2.7z" fill="currentColor" stroke="none"/>'),
   info:SVG('<circle cx="12" cy="12" r="9"/><path d="M12 11v5.2"/><circle cx="12" cy="7.9" r="1.1" fill="currentColor" stroke="none"/>'),
   no:SVG('<path d="M7 13v-8a1 1 0 0 0-1-1h-2a1 1 0 0 0-1 1v7a1 1 0 0 0 1 1h3a4 4 0 0 1 4 4v1a2 2 0 0 0 4 0v-5h3a2 2 0 0 0 2-2l-1-5a2 3 0 0 0-2-2h-7a3 3 0 0 0-3 3"/>')
  };
  const PUNTOS='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="2" fill="currentColor"/><circle cx="12" cy="12" r="2" fill="currentColor"/><circle cx="19" cy="12" r="2" fill="currentColor"/></svg>';
  let menu=null,origen=null;
  function cerrar(){if(menu){menu.remove();menu=null;}if(origen){origen.setAttribute('aria-expanded','false');origen=null;}}
  function secundarios(card){
   const lista=[];
   SEC.forEach(function(par){
    const b=Array.prototype.find.call(card.querySelectorAll(par[0]),function(x){return !x.closest('.mr-mas-menu');});
    if(b)lista.push({b:b,etq:par[1],ico:par[2]});
   });
   return lista;
  }
  function abrir(card,kebab){
   cerrar();
   const items=secundarios(card);if(!items.length)return;
   menu=document.createElement('div');menu.className='mr-mas-menu';menu.setAttribute('role','menu');
   items.forEach(function(i){
    const it=document.createElement('button');it.type='button';it.className='mr-mas-item';it.setAttribute('role','menuitem');
    it.innerHTML=ICO[i.ico]+'<span></span>';it.lastChild.textContent=i.etq;it.disabled=!!i.b.disabled;
    it.addEventListener('click',function(){cerrar();i.b.click();});
    menu.appendChild(it);
   });
   document.body.appendChild(menu);
   const r=kebab.getBoundingClientRect(),w=menu.offsetWidth,h=menu.offsetHeight;
   const x=Math.min(Math.max(8,r.right-w),window.innerWidth-w-8);
   let y=r.bottom+6;if(y+h>window.innerHeight-8)y=Math.max(8,r.top-h-6);
   menu.style.left=x+'px';menu.style.top=y+'px';
   kebab.setAttribute('aria-expanded','true');origen=kebab;
  }
  function preparar(card){
   if(card.querySelector(CARDS)||card.classList.contains('fila-album'))return;
   const acc=card.querySelector(ACC);if(!acc)return;
   const sec=secundarios(card);if(!sec.length)return;
   card.querySelectorAll(SEC.map(function(p){return p[0];}).join(',')).forEach(function(b){if(!b.closest('.mr-mas-menu'))b.classList.add('mr-mas-oculto');});
   if(card.querySelector('.mr-mas-btn'))return;
   const k=document.createElement('button');k.type='button';k.className='mr-mas-btn';k.title='Más opciones';
   k.setAttribute('aria-label','Más opciones');k.setAttribute('aria-haspopup','menu');k.setAttribute('aria-expanded','false');k.innerHTML=PUNTOS;
   k.addEventListener('click',function(e){e.stopPropagation();if(origen===k){cerrar();}else{abrir(card,k);}});
   acc.appendChild(k);
  }
  function revisar(){document.querySelectorAll(CARDS).forEach(preparar);}
  document.addEventListener('click',function(e){if(menu&&!(e.target.closest&&e.target.closest('.mr-mas-menu')))cerrar();});
  document.addEventListener('keydown',function(e){if(e.key==='Escape')cerrar();});
  window.addEventListener('resize',cerrar);window.addEventListener('scroll',cerrar,true);
  let espera=null;
  new MutationObserver(function(){clearTimeout(espera);espera=setTimeout(revisar,250);}).observe(document.body,{childList:true,subtree:true});
  revisar();
 })();
 /* 11) Una sola pestaña «Guardadas»: ya no hace falta el botón «Recomendaciones» */
 (function(){
  const rec=document.getElementById('tab-recomendaciones'),gua=document.getElementById('tab-guardadas');
  if(!rec||!gua)return;
  gua.addEventListener('click',function(e){
   if(gua.classList.contains('activa')){e.stopImmediatePropagation();e.preventDefault();rec.click();}
  },true);
  function texto(){
   const nodo=gua.firstChild;if(!nodo||nodo.nodeType!==3)return;
   const v=gua.classList.contains('activa')?'↩ Volver a recomendaciones · ':'⭐ Guardadas ';
   if(nodo.nodeValue!==v)nodo.nodeValue=v;
  }
  new MutationObserver(texto).observe(gua,{attributes:true,attributeFilter:['class']});
  texto();
 })();
 /* 12) La muestra de 30 s se reproduce en línea, debajo de la canción (nunca en ventana emergente) */
 (function(){
  const TARJ='article.cancion,article.mr-cancion-guardada,.pista,.fila-cancion,.publicacion-mejor,.item-cancion,.tarjeta,article';
  function quitarAnteriores(){
   document.querySelectorAll('.mr-muestra-linea').forEach(function(x){
    const a=x.querySelector('audio');if(a){try{a.pause();}catch(_){}}
    x.remove();
   });
  }
  function colocar(boton,linea){
   const nodo=boton&&boton.closest?boton.closest(TARJ):null;
   if(nodo){nodo.appendChild(linea);}
   else{linea.classList.add('mr-muestra-suelta');document.body.appendChild(linea);}
  }
  function cerrarBoton(linea,audio){
   const c=document.createElement('button');c.type='button';c.className='mr-rep-cerrar';c.textContent='✕';c.title='Cerrar';c.setAttribute('aria-label','Cerrar reproductor');
   c.addEventListener('click',function(){if(audio){try{audio.pause();}catch(_){}}linea.remove();});
   return c;
  }
  window.mrMuestraEnLinea=async function(boton,url,opciones){
   quitarAnteriores();
   const linea=document.createElement('div');linea.className='mr-muestra-linea';linea.setAttribute('role','group');linea.setAttribute('aria-label','Muestra de 30 segundos');
   const audio=document.createElement('audio');audio.controls=true;audio.preload='none';
   if(opciones&&opciones.titulo)audio.dataset.titulo=opciones.titulo;
   if(opciones&&opciones.artista)audio.dataset.artista=opciones.artista;
   audio.src=url;
   linea.appendChild(audio);linea.appendChild(cerrarBoton(linea,audio));
   if(opciones&&(opciones.nota||opciones.enlace)){
    const n=document.createElement('div');n.className='mr-muestra-nota';
    if(opciones.nota)n.appendChild(document.createTextNode(opciones.nota+(opciones.enlace?' · ':'')));
    if(opciones.enlace){const a=document.createElement('a');a.href=opciones.enlace;a.target='_blank';a.rel='noopener noreferrer';a.textContent='Ver canción en el catálogo';n.appendChild(a);}
    linea.appendChild(n);
   }
   colocar(boton,linea);
   audio.addEventListener('ended',function(){linea.dataset.terminada='1';setTimeout(function(){linea.remove();},4000);});
   await audio.play();
   setTimeout(function(){try{audio.pause();audio.currentTime=0;linea.dataset.terminada='1';}catch(_){}},30000);
  };
  window.mrMuestraError=function(boton,mensaje){
   quitarAnteriores();
   const linea=document.createElement('div');linea.className='mr-muestra-linea';
   const m=document.createElement('span');m.className='mr-muestra-error';m.textContent=mensaje||'No se ha podido reproducir la muestra.';
   linea.appendChild(m);linea.appendChild(cerrarBoton(linea,null));
   colocar(boton,linea);
   setTimeout(function(){linea.remove();},7000);
  };
 })();
 /* 13) Carátula tocable: un toque reproduce la muestra, otro toque la para (si hay carátula; si no, sigue el botón 30 s) */
 (function(){
  const CARDS='article.cancion,article.mr-cancion-guardada,.pista,.fila-cancion,.publicacion-mejor,.tarjeta,.item-cancion';
  const B30='.boton-30,.boton-muestra,.b30,.mr-b30';
  const COVER='.portada-disco img,.portada-contenedor img,.mr-portada-contenedor img,img.portada,img.mr-portada,.portada-lista img,img.portada-lista';
  function preparar(card){
   if(card.dataset.mrCover==='1'||card.classList.contains('fila-album'))return;
   const b=card.querySelector(B30),img=card.querySelector(COVER);
   if(!b||!img)return;
   card.dataset.mrCover='1';
   const cont=img.closest('.portada-disco,.portada-contenedor,.mr-portada-contenedor,.portada-lista')||img.parentElement;
   cont.classList.add('mr-cover-tocable');cont.setAttribute('role','button');cont.tabIndex=0;
   cont.setAttribute('aria-label','Escuchar la muestra de 30 segundos; tócala otra vez para pararla');cont.title='Toca para escuchar 30 s (otra vez para parar)';
   const insignia=document.createElement('span');insignia.className='mr-cover-play';insignia.setAttribute('aria-hidden','true');insignia.textContent='▶';cont.appendChild(insignia);
   b.classList.add('mr-30-oculto');
   function accion(e){
    e.preventDefault();e.stopPropagation();
    const activo=card.querySelector('.mr-muestra-linea,.mr-rep-inline');
    if(activo){
     const terminada=activo.dataset.terminada==='1';
     const c=activo.querySelector('.mr-rep-cerrar');if(c){c.click();}else{activo.remove();}
     if(!terminada)return; /* sonando: este toque la para */
    }
    b.click();
   }
   cont.addEventListener('click',accion);
   cont.addEventListener('keydown',function(e){if(e.key==='Enter'||e.key===' ')accion(e);});
  }
  function revisar(){document.querySelectorAll(CARDS).forEach(preparar);}
  let espera=null;
  new MutationObserver(function(){clearTimeout(espera);espera=setTimeout(revisar,250);}).observe(document.body,{childList:true,subtree:true});
  revisar();
 })();
 /* 3) Copia de seguridad de las canciones guardadas */
 function exportar(){
  const p=document.querySelector('.mr-panel-guardadas');
  if(!p||p.querySelector('.mr-exportar'))return;
  const a=document.createElement('a');a.className='mr-exportar';a.href='/api/recomendaciones/guardadas/exportar';a.setAttribute('download','');a.textContent='⬇ Copia de seguridad de mis guardadas';
  p.insertBefore(a,p.firstChild);
 }
 new MutationObserver(exportar).observe(document.body,{childList:true,subtree:true});exportar();
})();
</script>
"""


BOTON_HTML = ''

LIMPIAR_CONTROLES_HTML = r"""
<style>
#boton-actualizar,#panel-actualizacion,[aria-label="Actualizar manualmente"],[title="Actualizar manualmente"]{display:none!important;visibility:hidden!important;pointer-events:none!important}
</style>
<script>
(function(){
 function quitar(){
  document.querySelectorAll('#boton-actualizar,#panel-actualizacion,[aria-label="Actualizar manualmente"],[title="Actualizar manualmente"]').forEach(function(n){n.remove();});
  document.querySelectorAll('button,a,[role="button"]').forEach(function(n){
   var t=(n.innerText||n.textContent||'').trim();
   if(t==='↻' || t==='⟳' || t==='⟲' || t==='↻ Actualizar') n.remove();
  });
 }
 quitar();
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',quitar);
 new MutationObserver(quitar).observe(document.documentElement,{childList:true,subtree:true});
})();
</script>
"""


def _pagina_portada(tipo="inicio"):
    html = (BASE / "portada.html").read_text(encoding="utf-8")
    html = html.replace("<body>", f'<body data-pagina="{tipo}">', 1)
    html = html.replace('href="#lista-youtube"', 'href="/listas/youtube"')
    html = html.replace('href="#lista-los40"', 'href="/listas/los40"')
    html = html.replace('href="#lista-canal-fiesta"', 'href="/listas/canal-fiesta"')
    estilos = """
<style>
body[data-pagina="inicio"] #listas-musicales{display:none}
body[data-pagina^="lista-"] main>.cabecera,
body[data-pagina^="lista-"] .selector-lanzamientos,
body[data-pagina^="lista-"] #estado,
body[data-pagina^="lista-"] #ultima-actualizacion,
body[data-pagina^="lista-"] #lista{display:none}
body[data-pagina="lista-youtube"] #lista-los40,
body[data-pagina="lista-youtube"] #lista-canal-fiesta{display:none}
body[data-pagina="lista-los40"] #lista-youtube,
body[data-pagina="lista-los40"] #lista-canal-fiesta{display:none}
body[data-pagina="lista-canal-fiesta"] #lista-youtube,
body[data-pagina="lista-canal-fiesta"] #lista-los40{display:none}
body[data-pagina^="lista-"] #listas-musicales{margin-top:0}
body[data-pagina^="lista-"] #listas-musicales>h2{margin-bottom:8px}
body[data-pagina^="lista-"] #listas-musicales>.sub{display:none}
</style>
"""
    estilos += """
<style>
/* Vistas de listas: identidad visual propia, manteniendo los datos y funciones existentes */
body[data-pagina="lista-youtube"]{--panel:#211a2b;--suave:#d0c2df;--verde:#ff6565;--rosa:#ff3333;--azul:#d72b2b;background:linear-gradient(140deg,#210d13,#111018 58%,#32151b)}
body[data-pagina="lista-youtube"] header{background:linear-gradient(110deg,#8f1019,#e62129 65%,#ff6262)}
body[data-pagina="lista-los40"]{--panel:#17283a;--suave:#c3d9ed;--verde:#5fe2d0;--rosa:#ff7b42;--azul:#168fe5;background:linear-gradient(140deg,#0c1c2c,#10101c 58%,#142e42)}
body[data-pagina="lista-los40"] header{background:linear-gradient(110deg,#075ca8,#1285c7 65%,#31c5dc)}
body[data-pagina="lista-canal-fiesta"]{--panel:#172a2b;--suave:#c0e3d7;--verde:#a7ed79;--rosa:#f0b943;--azul:#20a77c;background:linear-gradient(140deg,#102522,#10101c 58%,#183a2f)}
body[data-pagina="lista-canal-fiesta"] header{background:linear-gradient(110deg,#075a43,#078b66 65%,#8ccf53)}
body[data-pagina="lista-youtube"] nav a[href="/listas/youtube"],
body[data-pagina="lista-los40"] nav a[href="/listas/los40"],
body[data-pagina="lista-canal-fiesta"] nav a[href="/listas/canal-fiesta"]{background:var(--rosa);color:#fff;font-weight:bold}
body[data-pagina="lista-youtube"] .actualizar-lista{background:linear-gradient(100deg,#b71924,#ff4444)}
body[data-pagina="lista-los40"] .actualizar-lista{background:linear-gradient(100deg,#0874bd,#27b6d4)}
body[data-pagina="lista-canal-fiesta"] .actualizar-lista{background:linear-gradient(100deg,#08734f,#9acb42)}
body[data-pagina^="lista-"] main>.cabecera,
body[data-pagina^="lista-"] main>.botones,
body[data-pagina^="lista-"] #estado,
body[data-pagina^="lista-"] #ultima-actualizacion,
body[data-pagina^="lista-"] #lista{display:none!important}
body[data-pagina^="lista-"] #listas-musicales{margin-top:0;padding-top:0;border-top:0}
body[data-pagina^="lista-"] #listas-musicales>h2{font-size:30px;margin-bottom:8px}
body[data-pagina^="lista-"] #listas-musicales>.sub{display:none}
</style>
"""
    html = html.replace("</head>", estilos + "\n</head>", 1)
    script_vista = """
<script>
(()=> {
 const pagina=document.body.dataset.pagina||"inicio";
 const config={
  "lista-youtube":{titulo:"Tendencias YouTube",subtitulo:"Lo que está marcando tendencia en YouTube",nav:"/listas/youtube"},
  "lista-los40":{titulo:"Los 40",subtitulo:"La lista musical de Los 40",nav:"/listas/los40"},
  "lista-canal-fiesta":{titulo:"Canal Fiesta",subtitulo:"Los éxitos de Canal Fiesta",nav:"/listas/canal-fiesta"}
 };
 const vista=config[pagina];
 if(!vista)return;
 const h1=document.querySelector("header h1");
 if(h1)h1.textContent=(pagina==="lista-youtube"?"▶ ":pagina==="lista-los40"?"🎵 ":"📻 ")+vista.titulo;
 const lema=document.querySelector("header p");
 if(lema)lema.textContent=vista.subtitulo;
 const h2=document.querySelector("#listas-musicales>h2");
 if(h2)h2.textContent=vista.titulo;
 document.querySelectorAll("nav a").forEach(a=>{
  a.classList.toggle("activo",a.getAttribute("href")===vista.nav);
 });
})();
</script>
"""
    return html.replace("</body>", script_vista + BOTON_HTML + LIMPIAR_CONTROLES_HTML + "\n</body>")

@app.get("/")
def inicio():
    return _pagina_portada("inicio")

@app.get("/listas/<tipo>")
def pagina_lista(tipo):
    if tipo not in ("youtube", "los40", "canal-fiesta"):
        return "Lista no encontrada", 404
    return _pagina_portada("lista-" + tipo)

# Caché en memoria para no volver a leer el archivo de portada completo en cada clic.
_cache_portada = {"mtime": None, "publicaciones": []}
_candado_cache_portada = threading.Lock()


def _fecha_clave_portada(valor):
    """Devuelve una clave numérica de fecha y descarta fechas inválidas o futuras."""
    texto = str(valor or "").strip()
    coincidencia = re.match(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$", texto)
    if not coincidencia:
        return None
    anio, mes, dia = coincidencia.groups()
    try:
        anio = int(anio)
        mes_num = int(mes or 0)
        dia_num = int(dia or 0)
        fecha_base = date(anio, mes_num or 1, dia_num or 1)
    except (TypeError, ValueError):
        return None
    hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()
    if fecha_base > hoy:
        return None
    return (anio, mes_num, dia_num)


def _tipo_normalizado_portada(valor):
    tipo = str(valor or "").strip().casefold()
    if tipo in ("single", "singles"):
        return "Single"
    if tipo in ("album", "álbum", "albums", "álbumes"):
        return "Album"
    return tipo


@app.get("/api/portada")
def api_portada():
    """Devuelve solo las 12 o 32 novedades del tipo solicitado, sin fechas futuras."""
    tipo = _tipo_normalizado_portada(request.args.get("tipo") or "Single")
    if tipo not in ("Single", "Album"):
        return jsonify({"error": "Tipo de publicación no válido."}), 400
    try:
        cantidad = int(request.args.get("cantidad", "12"))
    except (TypeError, ValueError):
        cantidad = 12
    if cantidad not in (12, 32):
        cantidad = 12

    ruta = BASE / "portada.json"
    try:
        mtime = ruta.stat().st_mtime_ns
        with _candado_cache_portada:
            if _cache_portada["mtime"] != mtime:
                datos = json.loads(ruta.read_text(encoding="utf-8"))
                if not isinstance(datos, list):
                    raise ValueError("El archivo de portada no contiene una lista.")
                _cache_portada["publicaciones"] = datos
                _cache_portada["mtime"] = mtime
            publicaciones = list(_cache_portada["publicaciones"])
    except (OSError, json.JSONDecodeError, ValueError):
        app.logger.exception("No se pudo cargar el catálogo de portada.")
        return jsonify({"error": "No se han podido cargar las publicaciones."}), 503

    filtradas = []
    for publicacion in publicaciones:
        if not isinstance(publicacion, dict):
            continue
        if _tipo_normalizado_portada(publicacion.get("tipo")) != tipo:
            continue
        fecha = str(publicacion.get("fecha") or "").strip()
        clave_fecha = _fecha_clave_portada(fecha)
        if fecha and clave_fecha is None:
            continue
        filtradas.append((clave_fecha or (0, 0, 0), publicacion))

    filtradas.sort(
        key=lambda item: (bool(item[0][0]), item[0], str(item[1].get("titulo") or "").casefold()),
        reverse=True,
    )
    respuesta = jsonify({
        "tipo": tipo,
        "total": len(filtradas),
        "publicaciones": [item[1] for item in filtradas[:cantidad]],
    })
    respuesta.headers["Cache-Control"] = "public, max-age=180"
    return respuesta



@app.get("/api/portada/recomendados")
def api_portada_recomendados():
    """Últimas publicaciones de los 50 artistas con más canciones en Mi música."""
    try:
        cantidad = int(request.args.get("cantidad", "12"))
    except (TypeError, ValueError):
        cantidad = 12
    if cantidad not in (12, 32):
        cantidad = 12

    ruta_biblioteca = BASE / "mi_musica.json"
    try:
        biblioteca = _biblioteca_completa()
        if not isinstance(biblioteca, list):
            raise ValueError("La biblioteca no contiene una lista.")
    except (OSError, json.JSONDecodeError, ValueError):
        app.logger.exception("No se pudo leer la biblioteca para las publicaciones recomendadas.")
        return jsonify({"error": "No se ha podido leer tu biblioteca musical."}), 503

    conteo_artistas = {}
    for pista in biblioteca:
        if not isinstance(pista, dict):
            continue
        artista = str(pista.get("artista") or "").strip()
        if not artista:
            continue
        clave = normalizar_texto(artista)
        if not clave:
            continue
        entrada = conteo_artistas.setdefault(clave, {"nombre": artista, "total": 0})
        entrada["total"] += 1

    top_artistas = sorted(
        conteo_artistas.items(),
        key=lambda item: (-item[1]["total"], item[1]["nombre"].casefold())
    )[:50]
    claves_top = {clave for clave, _ in top_artistas}

    ruta_portada = BASE / "portada.json"
    try:
        mtime = ruta_portada.stat().st_mtime_ns
        with _candado_cache_portada:
            if _cache_portada["mtime"] != mtime:
                datos = json.loads(ruta_portada.read_text(encoding="utf-8"))
                if not isinstance(datos, list):
                    raise ValueError("El archivo de portada no contiene una lista.")
                _cache_portada["publicaciones"] = datos
                _cache_portada["mtime"] = mtime
            publicaciones = list(_cache_portada["publicaciones"])
    except (OSError, json.JSONDecodeError, ValueError):
        app.logger.exception("No se pudo cargar el catálogo para las publicaciones recomendadas.")
        return jsonify({"error": "No se han podido cargar las publicaciones."}), 503

    filtradas = []
    for publicacion in publicaciones:
        if not isinstance(publicacion, dict):
            continue
        tipo = _tipo_normalizado_portada(publicacion.get("tipo"))
        if tipo not in ("Single", "Album"):
            continue
        artista = normalizar_texto(publicacion.get("artista") or "")
        if not artista or artista not in claves_top:
            continue
        fecha = str(publicacion.get("fecha") or "").strip()
        clave_fecha = _fecha_clave_portada(fecha)
        if fecha and clave_fecha is None:
            continue
        filtradas.append((clave_fecha or (0, 0, 0), publicacion))

    filtradas.sort(
        key=lambda item: (
            bool(item[0][0]),
            item[0],
            str(item[1].get("titulo") or "").casefold()
        ),
        reverse=True
    )
    respuesta = jsonify({
        "tipo": "Recomendados",
        "total_artistas": len(top_artistas),
        "total": len(filtradas),
        "publicaciones": [item[1] for item in filtradas[:cantidad]],
    })
    respuesta.headers["Cache-Control"] = "public, max-age=180"
    return respuesta

# --- Descargas de la página Programas: asistente y copia de seguridad ---------
_CARPETA_ASISTENTE = BASE.parent / "asistente"
_ARCHIVOS_COPIA = [
    # (ruta en el ordenador, ruta dentro del ZIP)
    ("mi_musica.json", "app/mi_musica.json"),
    ("mr_ajustes.json", "app/mr_ajustes.json"),
    ("recomendaciones_guardadas.json", "app/recomendaciones_guardadas.json"),
    ("portada.json", "app/portada.json"),
    ("resumenes_musicales.json", "app/resumenes_musicales.json"),
    ("../mi_radar_musical.csv", "mi_radar_musical.csv"),
    ("../lanzamientos.json", "lanzamientos.json"),
    ("../artistas_unicos.txt", "artistas_unicos.txt"),
]
_LEEME_COPIA = """COPIA DE SEGURIDAD DE MI RADAR MUSICAL
=====================================
Contiene tus datos: Mi música, ajustes, recomendaciones guardadas, artistas
y lanzamientos. NO contiene la clave de Gemini (por seguridad).

Para restaurarla: copia el contenido de este ZIP dentro de la carpeta del
proyecto Mi Radar Musical, respetando las carpetas (lo de app/ va en app/),
y acepta sustituir los archivos. Después abre «Iniciar Mi Radar Musical.bat».
"""


def _zip_respuesta(nombre_zip, entradas):
    import io
    import zipfile
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta, nombre in entradas:
            if isinstance(ruta, bytes):
                z.writestr(nombre, ruta)
            else:
                z.write(ruta, nombre)
    memoria.seek(0)
    return Response(memoria.getvalue(), mimetype="application/zip", headers={
        "Content-Disposition": "attachment; filename=" + nombre_zip,
        "Cache-Control": "no-store",
    })


@app.get("/descargas/asistente-radar.zip")
def descargar_asistente():
    """ZIP con el asistente automático, su instalador y los grupos de acciones de Mp3tag."""
    if not _CARPETA_ASISTENTE.is_dir():
        return jsonify({"error": "No se encuentra la carpeta del asistente en el proyecto."}), 404
    entradas = [
        (ruta, "Asistente Descargar Radar/" + ruta.relative_to(_CARPETA_ASISTENTE).as_posix())
        for ruta in sorted(_CARPETA_ASISTENTE.rglob("*")) if ruta.is_file()
    ]
    return _zip_respuesta("Asistente-Descargar-Radar.zip", entradas)


@app.get("/descargas/copia-de-seguridad.zip")
def descargar_copia_seguridad():
    """ZIP con los datos personales de Mi Radar Musical (sin claves)."""
    entradas = [(_LEEME_COPIA.encode("utf-8"), "LEEME_COPIA.txt")]
    for origen, nombre in _ARCHIVOS_COPIA:
        ruta = (BASE / origen).resolve()
        if ruta.is_file():
            entradas.append((ruta, nombre))
    carpeta_listas = BASE / "listas_cache"
    if carpeta_listas.is_dir():
        for ruta in sorted(carpeta_listas.glob("*.json")):
            entradas.append((ruta, "app/listas_cache/" + ruta.name))
    return _zip_respuesta("Mi-Radar-Musical-copia-" + date.today().isoformat() + ".zip", entradas)


@app.get("/programas")
def pagina_programas():
    pagina = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Programas · Mi Radar Musical</title>
<style>
:root{color-scheme:dark;--panel:#1b1b2d;--texto:#f7f5ff;--suave:#b8b6cf;--verde:#55e6bd}
*{box-sizing:border-box}
body{margin:0;background:linear-gradient(140deg,#17152d,#10101c 55%,#26152e);color:var(--texto);font-family:Segoe UI,Arial,sans-serif;min-height:100vh}
header{box-sizing:border-box;height:152px;min-height:152px;display:flex;flex-direction:column;justify-content:center;overflow:hidden;padding:24px 6%;background:linear-gradient(110deg,#d95a12 0%,#ff982b 65%,#ffd166 100%);color:#281506}
h1{font-size:clamp(32px,6vw,52px);line-height:1.1;margin:10px 0 8px;color:#281506}header p{margin:0;color:#38200d;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
nav{display:flex;gap:10px;flex-wrap:wrap;padding:18px 6%;border-bottom:1px solid #ffffff18}
nav a{color:#e8e5ff;text-decoration:none;background:#ffffff12;padding:10px 15px;border-radius:22px;font-size:14px}
nav a.activo{background:#c94f79;color:#fff;font-weight:bold}
main{max-width:1000px;margin:auto;padding:30px 6%}
.programa{padding:20px;margin:12px 0;background:var(--panel);border:1px solid #ffffff18;border-radius:15px}
.programa h2{margin:0 0 8px;font-size:clamp(22px,3vw,28px)}
.programa p{color:var(--suave);line-height:1.5}
.programa h3{margin:22px 0 4px;font-size:18px}
.descargar{display:inline-block;padding:10px 15px;background:#2b765f;color:white;text-decoration:none;border-radius:20px;font-weight:bold}
.boton-estilos{display:inline-block;padding:12px 18px;background:#326de6;color:white;border:0;border-radius:20px;font-size:15px;font-weight:800;cursor:pointer}
.boton-estilos:hover{background:#4782ff}
.aviso{font-size:13px;color:var(--suave);line-height:1.5}
.modal-estilos[hidden]{display:none}
.modal-estilos{position:fixed;inset:0;z-index:30000;background:#000c;display:flex;align-items:center;justify-content:center;padding:16px}
.caja-estilos{width:min(720px,100%);max-height:86vh;overflow:auto;background:#171b29;color:#fff;border:1px solid #ffffff25;border-radius:16px;padding:20px;box-shadow:0 12px 45px #0009}
.cabecera-estilos{display:flex;align-items:center;justify-content:space-between;gap:12px}
.cabecera-estilos h2{margin:0;font-size:24px}
.cerrar-estilos{background:#34394a;border:0;border-radius:9px;padding:9px 12px;color:#fff;cursor:pointer}
.texto-estilos{color:var(--suave);line-height:1.5}
.copiar-todos-estilos{background:#326de6;border:0;border-radius:10px;padding:11px 15px;color:#fff;font-weight:800;cursor:pointer;margin:0 0 12px}
.lista-estilos-copiables{display:flex;flex-wrap:wrap;gap:8px}
.estilo-copiable{background:#242b40;border:1px solid #536fae;border-radius:18px;padding:9px 13px;color:#fff;cursor:pointer}
.estilo-copiable:hover{background:#344b78}
.estado-copiar-estilos{color:var(--verde);min-height:20px;font-size:13px}
footer{text-align:center;color:var(--suave);font-size:12px;padding:30px}
.paso-a-paso{counter-reset:paso;list-style:none;padding:0;margin:16px 0}
.paso-a-paso li{counter-increment:paso;position:relative;padding:4px 0 12px 44px;color:var(--suave);line-height:1.55}
.paso-a-paso li::before{content:counter(paso);position:absolute;left:0;top:2px;width:30px;height:30px;border-radius:50%;background:#2b765f;color:#fff;font-weight:800;display:flex;align-items:center;justify-content:center}
.paso-a-paso b{color:var(--texto)}
.programa code{background:#0d0f19;border:1px solid #ffffff1c;border-radius:6px;padding:1px 6px;color:#ffd9a0;font-size:13px;overflow-wrap:anywhere}
.acciones-script{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:14px 0}
.programa pre{max-height:420px;overflow:auto;background:#0d0f19;border:1px solid #ffffff1c;border-radius:10px;padding:14px;font-size:12.5px;line-height:1.45;color:#e7e4ff;white-space:pre}
#estado-copiar-script{color:var(--verde);font-size:13px;min-height:18px;margin:0}
</style>
</head>
<body>
<script>try{if(localStorage.getItem('mrWikipediaEnabled')==='0')document.body.dataset.wikipediaOff='1'}catch(e){}</script>
<header><div>Tu universo musical</div><h1>🧰 Programas</h1><p>Enlaces para descargar las herramientas de tu colección musical.</p></header>
<nav>
<a href="/">🏠 Portada</a>
<a href="/listas/youtube">▶ YouTube</a>
<a href="/listas/los40">🎵 LOS40</a>
<a href="/listas/canal-fiesta">📻 Canal Fiesta</a>
<a href="/lo-mejor">⭐ Lo mejor</a>
<a class="activo" href="/programas">🧰 Programas</a>

</nav>
<main>
<section class="programa"><h2>MediaHuman YouTube to MP3 Converter</h2><p>Descarga audio de vídeos y listas de reproducción. El enlace lleva a la web del desarrollador.</p><a class="descargar" href="https://www.mediahuman.com/es/7/?mh_product=youtubetomp3" target="_blank" rel="noopener noreferrer">Ir a la descarga oficial ↗</a></section>
<section class="programa"><h2>Mp3tag</h2><p>Editar etiquetas de canciones, artista, álbum y otros metadatos.</p><a class="descargar" href="https://www.mp3tag.de/en/download.html" target="_blank" rel="noopener noreferrer">Descargar desde Mp3tag ↗</a></section>
<section class="programa"><h2>ID3Remover</h2><p>Herramienta para eliminar etiquetas ID3 de archivos MP3. Es un programa antiguo; revisa la página y el archivo antes de instalarlo.</p><a class="descargar" href="https://sourceforge.net/projects/id3remover/files/" target="_blank" rel="noopener noreferrer">Ver archivos en SourceForge ↗</a></section>
<section class="programa"><h2>MP3Gain GUI</h2><p>Normaliza el volumen de archivos MP3. Enlace al proyecto original de MP3Gain.</p><a class="descargar" href="https://mp3gain.sourceforge.net/download.php" target="_blank" rel="noopener noreferrer">Descargar MP3Gain ↗</a></section>
<p class="aviso">Nota: los enlaces abren páginas externas. ID3Remover y MP3Gain son herramientas antiguas; crea una copia de seguridad antes de modificar archivos y comprueba que la versión sea compatible con tu Windows.</p>
<section class="programa" id="asistente-automatico"><h2>🤖 Asistente automático</h2>
<p>«Descargar Radar» procesa solo cada canción que descargas con MediaHuman: quita las etiquetas viejas con ID3 Remover, ajusta el volumen con MP3Gain, busca carátula, año y género (iTunes, Deezer y MusicBrainz) y hace que Mp3tag lo guarde todo con tus grupos de acciones <b>Uololo</b> y <b>Radar datos</b>.</p>
<div class="acciones-script"><a class="descargar" href="/descargas/asistente-radar.zip" download>⬇ Descargar el asistente (ZIP)</a></div>
<p class="aviso">El ZIP incluye el asistente, el instalador, la herramienta de diagnóstico, un ejemplo de configuración y los grupos de acciones de Mp3tag guardados.</p>
<h3>Instalarlo paso a paso</h3>
<ol class="paso-a-paso">
<li><b>Instala los programas</b> de esta página: MediaHuman, Mp3tag, ID3 Remover y MP3Gain. Deja <code>ID3Remover.exe</code> en el Escritorio y <code>mp3gain.exe</code> en <code>Escritorio\\Otros\\Descarga música\\95</code>. Abre Mp3tag una vez y ciérralo.</li>
<li><b>Descarga el asistente</b> con el botón de arriba y descomprime el ZIP (clic derecho → <i>Extraer todo</i>).</li>
<li>Entra en la carpeta y haz <b>doble clic en <code>Instalar_Asistente.bat</code></b>. Crea las carpetas, copia el asistente, busca los programas, prepara <code>configuracion.json</code>, instala en Mp3tag los grupos <b>Uololo</b> y <b>Radar datos</b> y pone en el Escritorio el acceso directo <b>Descargar Radar</b>. Si no encuentra algún programa, te abre <code>configuracion.json</code> para que escribas su ruta.</li>
<li>En <b>MediaHuman</b> → Preferencias, pon como carpeta de salida <code>Escritorio\\Otros\\Descarga música</code>.</li>
<li>En <b>Mp3tag</b> pulsa <code>Alt+5</code> y deja <b>marcados</b> «Uololo» y «Radar datos». Comprueba que el cuadro <b>Filtro</b> de abajo está vacío: si tiene texto, el asistente no ve la canción.</li>
<li>Haz <b>doble clic en «Descargar Radar»</b> en el Escritorio, descarga una canción y pulsa OK cuando te pregunte. No toques el ratón ni el teclado mientras trabaja en Mp3tag.</li>
</ol>
<h3>Si algo falla</h3>
<ol class="paso-a-paso">
<li>Clic derecho en <code>Diagnostico_Radar.ps1</code> (carpeta <code>Descargar Radar</code>) → <i>Ejecutar con PowerShell</i>. Muestra la configuración y las últimas líneas del registro.</li>
<li>El registro está en <code>Descargar Radar\\registro_auxiliar.txt</code> o, si Windows no deja escribir ahí, en <code>%TEMP%\\registro_auxiliar_radar.txt</code>.</li>
<li>Si cambias el archivo del asistente, <b>cierra antes su ventana de PowerShell</b>: solo puede haber una copia en marcha y, si no, seguiría la versión antigua.</li>
</ol>
</section>
<section class="programa" id="copia-seguridad"><h2>💾 Copia de seguridad y restaurar</h2>
<p>El programa completo de Mi Radar Musical está guardado en GitHub. Tus datos personales (Mi música, ajustes, recomendaciones guardadas) se guardan en este ordenador: descarga una copia de vez en cuando.</p>
<div class="acciones-script"><a class="descargar" href="/descargas/copia-de-seguridad.zip" download>⬇ Descargar copia de mis datos</a><a class="descargar" href="https://github.com/Maktub86/Mi-Radar-Musical" target="_blank" rel="noopener noreferrer">Proyecto en GitHub ↗</a></div>
<h3>Si cambias de ordenador o se rompe</h3>
<ol class="paso-a-paso">
<li><b>Instala Python 3</b> desde <a href="https://www.python.org/downloads/" target="_blank" rel="noopener noreferrer" style="color:#ffd9a0">python.org</a>. En el instalador marca <b>«Add python.exe to PATH»</b>.</li>
<li><b>Descarga el proyecto</b>: en GitHub pulsa <i>Code → Download ZIP</i> (o usa GitHub Desktop) y descomprímelo, por ejemplo en <code>Documentos\\GitHub\\Mi-Radar-Musical</code>.</li>
<li>En esa carpeta, escribe <code>powershell</code> en la barra de direcciones, pulsa Intro y ejecuta <code>py -m pip install flask</code>.</li>
<li><b>Recupera tus datos</b>: descomprime tu copia de seguridad dentro de la carpeta del proyecto y acepta sustituir los archivos.</li>
<li>Si usabas los resúmenes con IA, vuelve a crear <code>app\\gemini_api_key.txt</code> con tu clave (no se guarda en las copias por seguridad).</li>
<li>Doble clic en <b><code>Iniciar Mi Radar Musical.bat</code></b> y abre <code>http://127.0.0.1:5000</code> en el navegador.</li>
<li>Para el asistente de descargas, sigue los pasos de la sección <b>🤖 Asistente automático</b>.</li>
</ol>
</section>
<section class="programa"><h2>Estilos musicales</h2><p>Consulta la lista en una ventana independiente y copia un estilo concreto o todos los estilos de una vez.</p><button type="button" id="abrir-estilos" class="boton-estilos">🎼 Desplegar estilos musicales</button></section>
<section class="programa" id="actualizar-mi-musica"><h2>📋 Actualizar «Mi música»</h2>
<ol class="paso-a-paso">
<li>Abre la carpeta donde guardas tus canciones, pincha en la barra de direcciones de arriba, escribe <code>powershell</code> y pulsa Intro.</li>
<li>Copia este código, pégalo en la ventana azul (clic derecho) y pulsa Intro:</li>
</ol>
<pre id="texto-script">__SCRIPT_PS1__</pre>
<div class="acciones-script"><button type="button" id="copiar-script" class="boton-estilos">📋 Copiar el código</button><span id="estado-copiar-script" role="status"></span></div>
<ol class="paso-a-paso" start="3">
<li>En tu escritorio aparecerá <code>lista_mp3.txt</code>. Pásaselo a Claude y él actualiza «Mi música».</li>
</ol>
</section>
</main>
<div id="modal-estilos" class="modal-estilos" hidden role="dialog" aria-modal="true" aria-labelledby="titulo-estilos">
<div class="caja-estilos">
<div class="cabecera-estilos"><h2 id="titulo-estilos">🎼 Estilos musicales</h2><button type="button" id="cerrar-estilos" class="cerrar-estilos">Cerrar ✕</button></div>
<p class="texto-estilos">Pulsa un estilo para copiarlo. También puedes copiar la lista completa.</p>
<button type="button" id="copiar-todos-estilos" class="copiar-todos-estilos">📋 Copiar todos los estilos</button>
<div id="lista-estilos-copiables" class="lista-estilos-copiables"></div>
<p id="estado-copiar-estilos" class="estado-copiar-estilos" role="status"></p>
</div></div>
<script>
(function(){
 const estilos=["Pop","Rock","Pop Rock","R&B","Rumba / Flamenco","Fusión / Mestizaje","Urbana","Dance","Musical / BSO","Chill / Acústico","Autor / Raíz","Flamenco Pop","Latina","Disco","Flamenco de Autor","Dance Pop","Tropical"];
 const modal=document.getElementById("modal-estilos");
 const lista=document.getElementById("lista-estilos-copiables");
 const estado=document.getElementById("estado-copiar-estilos");
 async function copiar(texto){
  try{await navigator.clipboard.writeText(texto);estado.textContent="✓ Copiado al portapapeles.";}
  catch(e){window.prompt("Copia el texto:",texto);estado.textContent="Si no se copió automáticamente, copia el texto de la ventana.";}
 }
 for(const estilo of estilos){
  const b=document.createElement("button");b.type="button";b.className="estilo-copiable";b.textContent=estilo;b.title="Copiar "+estilo;
  b.addEventListener("click",()=>copiar(estilo));lista.appendChild(b);
 }
 document.getElementById("copiar-todos-estilos").addEventListener("click",()=>copiar(estilos.join("\\n")+"\\n\\nLatina: Salsa, Bachata, Merengue, Cumbia y Bolero."));
 document.getElementById("abrir-estilos").addEventListener("click",()=>{modal.hidden=false;document.getElementById("cerrar-estilos").focus();});
 function cerrar(){modal.hidden=true;}
 document.getElementById("cerrar-estilos").addEventListener("click",cerrar);
 modal.addEventListener("click",e=>{if(e.target===modal)cerrar();});
 document.addEventListener("keydown",e=>{if(e.key==="Escape")cerrar();});
})();
</script>
<script>
(function(){
 const b=document.getElementById("copiar-script"),pre=document.getElementById("texto-script"),est=document.getElementById("estado-copiar-script");
 if(!b||!pre)return;
 b.addEventListener("click",async()=>{try{await navigator.clipboard.writeText(pre.textContent);est.textContent="✓ Código copiado.";}catch(e){est.textContent="No se pudo copiar: selecciona el código y cópialo con Ctrl+C.";}});
})();
</script>
<footer>Mi Radar Musical</footer>
</body></html>"""
    return pagina.replace("__SCRIPT_PS1__", html.escape(CODIGO_LISTA_MP3))


CODIGO_LISTA_MP3 = r"""$s=New-Object -ComObject Shell.Application; $col=$null
Get-ChildItem -Recurse -Filter *.mp3 | ForEach-Object {
  $anio=$_.Directory.Name
  if ($anio -notmatch '^\d{4}$') {
    $f=$s.Namespace($_.DirectoryName)
    if ($col -eq $null) { $col=(0..400 | Where-Object { $f.GetDetailsOf($null,$_) -in 'Year','Año' })[0] }
    $anio=$f.GetDetailsOf($f.ParseName($_.Name),$col) -replace '\D',''
  }
  "$anio | $($_.Name)"
} | Sort-Object | Set-Content "$([Environment]::GetFolderPath('Desktop'))\lista_mp3.txt" -Encoding UTF8"""


@app.get("/lo-mejor")
def pagina_lo_mejor():
    return """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cantantes · Mi Radar Musical</title>
<style>
:root{color-scheme:dark;--suave:#b8b6cf;--panel:#1b1b2d;--verde:#55e6bd}
*{box-sizing:border-box}
body{margin:0;background:linear-gradient(140deg,#17152d,#10101c 55%,#26152e);color:#f7f5ff;font-family:Segoe UI,Arial,sans-serif;min-height:100vh}

header{box-sizing:border-box;height:152px;min-height:152px;display:flex;flex-direction:column;justify-content:center;overflow:hidden;padding:24px 6%;background:linear-gradient(110deg,#76233f 0%,#c94f79 65%,#f2a0a0 100%);color:#fff7fa}
h1{font-size:clamp(32px,6vw,52px);line-height:1.1;margin:10px 0 8px;color:#fff7fa}header p{color:#fff0f4;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
nav{display:flex;gap:10px;flex-wrap:wrap;padding:18px 6%;border-bottom:1px solid #ffffff18}
nav a{color:#e8e5ff;text-decoration:none;background:#ffffff12;padding:10px 15px;border-radius:22px;font-size:14px}
nav a.activo{background:#ff4fa3;color:#fff;font-weight:bold}
main{max-width:1100px;margin:auto;padding:28px 5%}
#buscar-artista{width:100%;padding:13px 15px;border-radius:12px;border:1px solid #ffffff25;background:#171827;color:#fff;font-size:16px;margin:0 0 16px}
#estado-lo-mejor{color:var(--suave);font-size:14px;margin:8px 0 18px}
.artista-mejor{background:var(--panel);border:1px solid #ffffff18;border-radius:14px;margin:10px 0;overflow:hidden}
.artista-mejor .canciones-populares{background:#30264b;border:1px solid #8b6ce0;border-radius:0 0 10px 10px;padding:12px 16px 14px;margin:0 8px 10px}
.artista-mejor .canciones-recientes{background:#193b32;border:1px solid #46c49b;border-radius:0 0 10px 10px;padding:12px 16px 14px;margin:0 8px 10px}
.artista-mejor .canciones-publicaciones{background:#463018;border:1px solid #e7a84e;border-radius:0 0 10px 10px;padding:12px 16px 14px;margin:0 8px 10px}
.artista-mejor .boton-populares{background:linear-gradient(100deg,#6043a0,#9876e8)}
.artista-mejor .boton-recientes{background:linear-gradient(100deg,#116b55,#36b58a)}
.artista-mejor .boton-publicaciones{background:linear-gradient(100deg,#995b19,#e6a33e);color:#211506}
.publicacion-mejor{padding:10px 0;border-top:1px solid #ffffff20}
.publicacion-mejor small{display:block;color:#f0c98e;margin-top:4px}
.cabecera-artista{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:15px 17px}
.cabecera-artista h2{font-size:18px;margin:0}
.botones-ranking{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.botones-ranking button{font-size:13px;padding:9px 11px}
button{cursor:pointer;border:0;border-radius:9px;padding:10px 13px;background:linear-gradient(100deg,#706bff,#b72d83);color:#fff;font-weight:700}
button:disabled{opacity:.55;cursor:wait}
.canciones-artista{padding:0 16px 14px}
.pista{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;align-items:center;padding:12px 0;border-top:1px solid #ffffff12}
.pista-titulo{font-weight:700}.pista-meta{font-size:12px;color:var(--suave);margin-top:4px}
.acciones-pista{display:grid;grid-template-columns:82px 42px 42px 42px;grid-template-rows:40px;grid-auto-flow:column;gap:7px;justify-content:start;align-content:start;align-items:stretch;width:max-content;min-width:229px;flex-wrap:nowrap}
.acciones-pista button{box-sizing:border-box;display:inline-flex;align-items:center;justify-content:center;line-height:1;vertical-align:middle;width:42px;height:40px;min-height:40px;padding:7px 3px;margin:0;min-width:42px;white-space:nowrap}
.acciones-pista .boton-30{grid-column:1;grid-row:1;width:82px;height:40px;min-height:40px;padding:8px 7px;font-weight:800;font-size:15px;min-width:82px}
.acciones-pista .boton-mediahuman{grid-column:2;grid-row:1;align-self:center}
.acciones-pista .boton-youtube{grid-column:3;grid-row:1}
.acciones-pista .boton-completa{grid-column:4;grid-row:1}
.boton-30,.boton-completa{background:#292d3b;border:1px solid #ffffff30;color:#fff;min-width:42px}
.boton-30{flex:0 0 82px;width:82px;background:linear-gradient(120deg,#ff4fa3,#8a4dff 52%,#20bde8);border:1px solid #ffffff50;box-shadow:0 3px 12px #8e42e833}
.boton-mediahuman{background:#238b55;color:#fff;border:1px solid #55c783;min-width:42px}
.boton-youtube{background:#e62129;color:#fff;min-width:42px}
.boton-youtube:hover{background:#ff333b}
.boton-wikipedia{display:inline-flex;align-items:center;justify-content:center;flex:0 0 30px;width:30px;height:30px;margin-left:8px;border-radius:5px;background:#777d88;color:#fff;font-weight:900;border:1px solid #a8adb6;cursor:pointer;text-decoration:none}
.historia-wikipedia{grid-column:1/-1;margin:9px 0;padding:12px;border-left:3px solid #aeb4c0;background:#ffffff0b;border-radius:7px;color:#e4e4ec;font-size:14px;line-height:1.5}
.historia-wikipedia a{color:#c9b0ff}
.barra-alfabetica{display:flex;flex-wrap:wrap;gap:5px;margin:10px 0 16px;position:sticky;top:6px;z-index:100;background:#17152deb;backdrop-filter:blur(12px);padding:10px;border:1px solid #ffffff20;border-radius:13px}
.barra-alfabetica button{min-width:30px;padding:7px 8px;background:#ffffff12;border:1px solid #ffffff20;color:#eee;border-radius:8px}
.barra-alfabetica button.activa{background:#ff4fa3;color:#fff;font-weight:900}
.barra-alfabetica .boton-estrella{font-size:17px;min-width:30px;padding:7px 8px;background:#ffffff12;border:1px solid #ffffff20;color:#eee}
.barra-alfabetica .boton-estrella.activa{background:#ff4fa3;color:#fff;font-weight:900;box-shadow:none}
#letra-actual{position:fixed;right:16px;bottom:22px;z-index:15000;background:#ff4fa3;color:#fff;font-size:24px;font-weight:900;width:48px;height:48px;border-radius:13px;display:flex;align-items:center;justify-content:center;box-shadow:0 5px 24px #0008;pointer-events:none}
#letra-actual[hidden]{display:none}
.reproductor-completo{width:100%;aspect-ratio:16/9;border:0;border-radius:12px;margin:12px 0;background:#000}

.boton-secundario{background:#ffffff12;border:1px solid #ffffff20}
.mensaje-pista{grid-column:1/-1;color:var(--suave);font-size:13px}
#modal-youtube[hidden]{display:none}
#modal-youtube{position:fixed;inset:0;z-index:20000;background:#000b;display:flex;align-items:center;justify-content:center;padding:18px}
.modal-caja{background:#1b1b2d;border:1px solid #ffffff25;border-radius:16px;width:min(700px,100%);max-height:85vh;overflow:auto;padding:18px}
.modal-top{display:flex;justify-content:space-between;gap:12px;align-items:center}.modal-top h2{font-size:20px;margin:0}
.resultado-youtube{display:block;width:100%;text-align:left;margin-top:8px;background:#ffffff0b;border:1px solid #ffffff18}
.resultado-youtube span{display:block;color:var(--suave);font-size:12px;margin-top:5px}
@media(max-width:600px){.cabecera-artista{align-items:flex-start;flex-direction:column}.pista{grid-template-columns:1fr}.acciones-pista{justify-content:flex-start}}
</style></head>
<body>
<header><div>Tu universo musical</div><h1>🎤 Cantantes</h1><p>Canciones más populares · Éxitos recientes · Últimas publicaciones</p></header>
<nav><a href="/">🏠 Portada</a><a href="/listas/youtube">▶ YouTube</a><a href="/listas/los40">🎵 LOS40</a><a href="/listas/canal-fiesta">📻 Canal Fiesta</a><a class="activo" href="/lo-mejor">🎤 Cantantes</a><a href="/programas">🧰 Programas</a></nav>
<main><input id="buscar-artista" type="search" placeholder="Buscar artista de tu lista…"><div id="alfabeto-lo-mejor" class="barra-alfabetica" aria-label="Buscar por inicial"></div><div id="letra-actual" hidden aria-live="polite"></div><div id="estado-lo-mejor" role="status">Cargando tus artistas…</div><div id="artistas-lo-mejor"></div></main>
<div id="modal-youtube" hidden role="dialog" aria-modal="true" aria-labelledby="titulo-modal-youtube"><div class="modal-caja"><div class="modal-top"><h2 id="titulo-modal-youtube">Elegir versión para MediaHuman</h2><button id="cerrar-modal" class="boton-secundario">Cerrar ✕</button></div><p id="estado-youtube">Buscando en YouTube…</p><div id="reproductor-completo"></div><div id="resultados-youtube"></div></div></div>
<script>
const estado=document.getElementById('estado-lo-mejor');
const contenedor=document.getElementById('artistas-lo-mejor');
const buscar=document.getElementById('buscar-artista');
const modal=document.getElementById('modal-youtube');
const estadoYoutube=document.getElementById('estado-youtube');
const resultadosYoutube=document.getElementById('resultados-youtube');
const reproductorCompleto=document.getElementById('reproductor-completo');
let artistas=[];
let inicialSeleccionada='';
const alfabetoLoMejor=document.getElementById('alfabeto-lo-mejor');
const letraActual=document.getElementById('letra-actual');
const letrasAlfabeto=['#',...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('')];
let mostrandoFavoritos=false;
let topArtistasColeccion=[];
let artistasBase=artistas;
const botonEstrella=nodo('button','boton-estrella','⭐');
botonEstrella.type='button';botonEstrella.title='Mostrar tus 40 artistas con más canciones';botonEstrella.setAttribute('aria-label','Mostrar tus 40 artistas con más canciones');
botonEstrella.addEventListener('click',async()=>{
 mostrandoFavoritos=!mostrandoFavoritos;
 if(mostrandoFavoritos&&!topArtistasColeccion.length){
  estado.textContent='Calculando tus 40 artistas con más canciones…';
  try{const r=await fetch('/api/lo-mejor/artistas',{cache:'no-store'});if(!r.ok)throw new Error();topArtistasColeccion=await r.json();}
  catch(e){mostrandoFavoritos=false;estado.textContent='No se ha podido cargar el top 40 de tu colección.';return;}
 }
 artistasBase=mostrandoFavoritos?topArtistasColeccion:artistas;
 inicialSeleccionada='';
 botonEstrella.classList.toggle('activa',mostrandoFavoritos);
 botonEstrella.title=mostrandoFavoritos?'Volver a todos los artistas':'Mostrar tus 40 artistas con más canciones';
 mostrarArtistas();
});
alfabetoLoMejor.appendChild(botonEstrella);
let modoFalta=false;
const botonFalta=nodo('button','boton-falta','🔎 Lo que me falta');
botonFalta.type='button';botonFalta.title='Tus 40 artistas con más canciones, con un desplegable de las 5 más populares que aún no tienes';
botonFalta.addEventListener('click',async()=>{
 if(botonFalta.disabled)return;
 if(modoFalta){
  modoFalta=false;contenedor.classList.remove('modo-falta');botonFalta.classList.remove('activa');botonFalta.textContent='🔎 Lo que me falta';
  mostrandoFavoritos=false;artistasBase=artistas;inicialSeleccionada='';botonEstrella.classList.remove('activa');botonEstrella.title='Mostrar tus 40 artistas con más canciones';
  mostrarArtistas();return;
 }
 botonFalta.disabled=true;botonFalta.textContent='Buscando…';
 try{
  if(!topArtistasColeccion.length){const r=await fetch('/api/lo-mejor/artistas',{cache:'no-store'});if(!r.ok)throw new Error();topArtistasColeccion=await r.json();}
  mostrandoFavoritos=true;artistasBase=topArtistasColeccion;inicialSeleccionada='';
  botonEstrella.classList.add('activa');botonEstrella.title='Volver a todos los artistas';
  modoFalta=true;contenedor.classList.add('modo-falta');botonFalta.classList.add('activa');
  mostrarArtistas();
  estado.textContent='Tus '+topArtistasColeccion.length+' artistas con más canciones. Abre «Me faltan (5)» en cada uno para ver sus 5 canciones más populares que aún no tienes.';
 }catch(e){estado.textContent='No se ha podido preparar «Lo que me falta» ahora mismo.';}
 finally{botonFalta.disabled=false;botonFalta.textContent=modoFalta?'↩ Salir de «Lo que me falta»':'🔎 Lo que me falta';}
});
alfabetoLoMejor.appendChild(botonFalta);
function normalizarNombre(v){return String(v||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleUpperCase('es');}
for(const letra of letrasAlfabeto){const b=nodo('button','',letra);b.type='button';b.dataset.letra=letra;b.addEventListener('click',()=>{inicialSeleccionada=inicialSeleccionada===letra?'':letra;mostrarArtistas();if(inicialSeleccionada&&inicialSeleccionada!=='#'){const caja=[...contenedor.querySelectorAll('.artista-mejor')].find(x=>normalizarNombre(x.querySelector('h2')?.textContent).startsWith(inicialSeleccionada));if(caja)caja.scrollIntoView({behavior:'smooth',block:'start'});}});alfabetoLoMejor.appendChild(b);}
window.addEventListener('scroll',()=>{const cajas=[...contenedor.querySelectorAll('.artista-mejor')];let actual='';for(const caja of cajas){if(caja.getBoundingClientRect().top<=180)actual=normalizarNombre(caja.querySelector('h2')?.textContent).charAt(0)||'';else break;}if(!actual&&cajas.length)actual=normalizarNombre(cajas[0].querySelector('h2')?.textContent).charAt(0)||'';letraActual.hidden=!actual;if(actual){letraActual.textContent=actual;for(const b of alfabetoLoMejor.querySelectorAll('button'))b.classList.toggle('activa',b.dataset.letra===actual);}});
const cacheGemini=new Map();
async function consultarGemini(tipo,nombre,artista){
 const clave=[tipo,normalizarNombre(nombre),normalizarNombre(artista||'')].join('|');
 if(!cacheGemini.has(clave)){
  cacheGemini.set(clave,(async()=>{
   try{
    const q=new URLSearchParams({tipo,nombre,artista:artista||''});
    const r=await fetch('/api/resumen-musical?'+q.toString(),{cache:'no-store',signal:AbortSignal.timeout(45000)});
    const d=await r.json();
    if(!r.ok||!d.encontrado||!d.resumen)return {encontrado:false,mensaje:d.error||'No se ha encontrado información en español para este resultado.'};
    return d;
   }catch(e){return {encontrado:false,mensaje:'No se ha podido cargar la información ahora mismo. Inténtalo de nuevo.'};}
  })());
 }
 const resultado=await cacheGemini.get(clave);
 if(!resultado.encontrado)cacheGemini.delete(clave);
 return resultado;
}
function mostrarInfoWikipedia(contenedor,info,tipo){
 let modal=document.getElementById('modal-info-musical');
 if(!modal){
  modal=nodo('div','');modal.id='modal-info-musical';modal.hidden=true;
  modal.style.cssText='position:fixed;inset:0;z-index:50000;background:#000b;display:flex;align-items:center;justify-content:center;padding:16px';
  const caja=nodo('section','');caja.style.cssText='width:min(680px,100%);max-height:85vh;overflow:auto;background:#171b29;color:#fff;border:1px solid #ffffff35;border-radius:16px;padding:20px;box-shadow:0 18px 60px #0009';
  const cabecera=nodo('div','');cabecera.style.cssText='display:flex;align-items:center;justify-content:space-between;gap:12px';
  const titulo=nodo('h2','','Información musical');titulo.id='titulo-modal-info-musical';titulo.style.margin='0';
  const cerrar=nodo('button','','Cerrar ✕');cerrar.type='button';cerrar.addEventListener('click',()=>{modal.hidden=true;if(modal._boton)modal._boton.focus();});
  cabecera.append(titulo,cerrar);
  const cuerpo=nodo('div','');cuerpo.id='contenido-modal-info-musical';cuerpo.style.cssText='line-height:1.65;margin-top:14px';
  caja.append(cabecera,cuerpo);modal.appendChild(caja);
  modal.addEventListener('click',e=>{if(e.target===modal){modal.hidden=true;if(modal._boton)modal._boton.focus();}});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!modal.hidden){modal.hidden=true;if(modal._boton)modal._boton.focus();}});
  document.body.appendChild(modal);
 }
 document.getElementById('titulo-modal-info-musical').textContent=(tipo==='artista'?'Biografía de ':'Sobre la canción: ')+(info.nombre||info.titulo||'Información musical');
 const cuerpo=document.getElementById('contenido-modal-info-musical');cuerpo.replaceChildren();
 const motor=String(info.motor||info.fuente_tipo||'').toLowerCase();
 let etiqueta='';
 if(motor==='gemini'||motor==='google') etiqueta='✨ Información generada por Gemini (sin búsqueda web)';
 else if(motor==='groq') etiqueta='⚡ Información generada por Groq (alternativa a Gemini)';
 else if(motor==='web'||motor==='wikipedia') etiqueta='🌐 Información consultada en la web';
 else etiqueta='Información musical generada automáticamente';
 const atribucion=nodo('p','atribucion-motor',etiqueta);
 atribucion.style.cssText='margin:0 0 12px;color:#c9b0ff;font-size:0.9em;font-weight:700';
 cuerpo.appendChild(atribucion);
 const p=nodo('p','',info.resumen||'');p.style.whiteSpace='pre-line';cuerpo.appendChild(p);
 const fuentesValidas=(info.fuentes||[]).filter(f=>f.url&&String(f.url).startsWith('https://'));
 if(motor==='gemini'&&!fuentesValidas.length){
  const avisoFuentes=nodo('p','','Gemini no ha proporcionado enlaces de fuentes para esta ficha.');
  avisoFuentes.style.cssText='margin-top:12px;color:#c5c8d3;font-size:0.9em';
  cuerpo.appendChild(avisoFuentes);
 }
 if(info.aviso_gemini){const aviso=nodo('p','',String(info.aviso_gemini));aviso.style.cssText='margin-top:14px;padding:10px;border-radius:8px;background:#5b3b162e;color:#ffd9a3;font-size:0.92em';cuerpo.appendChild(aviso);}
 fuentesValidas.forEach(f=>{const a=nodo('a','','Fuente: '+(f.titulo||f.url)+' ↗');a.href=f.url;a.target='_blank';a.rel='noopener noreferrer';a.style.cssText='display:block;margin-top:8px;color:#c9b0ff;font-weight:700';cuerpo.appendChild(a);});
 modal._boton=contenedor.querySelector('button.boton-wikipedia')||null;modal.hidden=false;
}
let audioActivo=null;
let temporizador=null;
function botonMinimizar(zona,boton,etiqueta,caja){
 const b=nodo('button','mr-minimizar','▲ Minimizar');b.type='button';b.title='Ocultar esta lista';
 b.addEventListener('click',()=>{zona.hidden=true;boton.textContent=etiqueta;boton.dataset.error='';try{caja.scrollIntoView({behavior:'smooth',block:'nearest'});}catch(_){}});
 return b;
}
function selectorArtista(nombre,d,caja,tipo,boton){
 const linea=nodo('div','mr-artista-deezer');
 const info=nodo('span','mr-artista-info','Artista en Deezer: '+(d.artista||nombre)+(d.seguidores?' ('+Number(d.seguidores).toLocaleString('es-ES')+' seguidores)':''));
 const cambiar=nodo('button','mr-artista-cambiar','¿No es este artista?');cambiar.type='button';
 const lista=nodo('div','mr-artista-candidatos');lista.hidden=true;
 async function elegir(id){
  lista.replaceChildren(nodo('div','mr-cand-msg','Guardando tu elección…'));
  try{
   const r=await fetch('/api/lo-mejor/artista-correcto',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({artista:nombre,deezer_id:id})});
   const j=await r.json();if(!r.ok)throw new Error(j.error||'No se ha podido guardar.');
   caja.querySelectorAll('.canciones-populares,.canciones-recientes,.canciones-faltan').forEach(z=>{z.dataset.cargado='';z.replaceChildren();z.hidden=true;});
   const botones=caja.querySelectorAll('.boton-populares,.boton-recientes');botones.forEach(b=>{b.dataset.error='';});
   await cargarTop(nombre,caja,boton,tipo);
  }catch(e){lista.replaceChildren(nodo('div','mr-cand-msg',e.message||'Error'));}
 }
 cambiar.addEventListener('click',async()=>{
  if(!lista.hidden){lista.hidden=true;return;}
  lista.hidden=false;lista.replaceChildren(nodo('div','mr-cand-msg','Buscando artistas con ese nombre…'));
  try{
   const r=await fetch('/api/lo-mejor/candidatos?artista='+encodeURIComponent(nombre),{cache:'no-store'});
   const c=await r.json();if(!r.ok)throw new Error(c.error||'No se han podido buscar artistas.');
   lista.replaceChildren(nodo('div','mr-cand-msg','Elige el artista correcto (se recordará):'));
   for(const a of c.candidatos||[]){
    const b=nodo('button','mr-cand','');b.type='button';
    b.appendChild(nodo('strong','',a.nombre+(a.seguidores?' · '+Number(a.seguidores).toLocaleString('es-ES')+' seguidores':'')));
    b.appendChild(nodo('small','',(a.canciones&&a.canciones.length)?'Canciones: '+a.canciones.join(' · '):'Sin canciones destacadas'));
    if(String(a.id)===String(d.deezer_id))b.classList.add('mr-cand-actual');
    b.addEventListener('click',()=>elegir(String(a.id)));
    lista.appendChild(b);
   }
   if(c.fijado){const auto=nodo('button','mr-cand mr-cand-auto','Volver a elegir automáticamente');auto.type='button';auto.addEventListener('click',()=>elegir(''));lista.appendChild(auto);}
  }catch(e){lista.replaceChildren(nodo('div','mr-cand-msg',e.message||'Error'));}
 });
 linea.append(info,cambiar,lista);return linea;
}
function insigniaYaTengo(){const s=nodo('span','mr-ya-tengo');s.title='Esta canción ya está en Mi música';s.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Ya la tienes</span>';return s;}
function nodo(tag,clase,texto){const n=document.createElement(tag);if(clase)n.className=clase;if(texto!==undefined)n.textContent=texto;return n;}
function mostrarArtistas(){
 const q=buscar.value.trim().toLocaleLowerCase('es');
 const filtrados=artistasBase.filter(a=>{const nombre=a.NombreOriginal||a.NombreNormalizado||'',ini=normalizarNombre(nombre).charAt(0)||'#';const coincide=!inicialSeleccionada||(inicialSeleccionada==='#'?!/^[A-Z]/.test(normalizarNombre(nombre)):ini===inicialSeleccionada);return nombre.toLocaleLowerCase('es').includes(q)&&coincide;}).sort((a,b)=>mostrandoFavoritos?((Number(b.cancionesEnColeccion)||0)-(Number(a.cancionesEnColeccion)||0)||(a.NombreOriginal||a.NombreNormalizado||'').localeCompare(b.NombreOriginal||b.NombreNormalizado||'','es',{sensitivity:'base'})):(a.NombreOriginal||a.NombreNormalizado||'').localeCompare(b.NombreOriginal||b.NombreNormalizado||'','es',{sensitivity:'base'}));
 contenedor.replaceChildren();
 for(const artista of filtrados){
  const nombre=artista.NombreOriginal||artista.NombreNormalizado;
  const caja=nodo('section','artista-mejor');
  const cabecera=nodo('div','cabecera-artista');
  cabecera.appendChild(nodo('h2','',nombre+(artista.cancionesEnColeccion?' · '+artista.cancionesEnColeccion+' canciones':'')));
  const huecoWiki=nodo('span','');huecoWiki.style.marginRight='auto';
  const wikiArtista=nodo('button','boton-wikipedia','I');wikiArtista.type='button';
  wikiArtista.dataset.resumenTipo='artista';wikiArtista.dataset.resumenNombre=nombre;wikiArtista.dataset.resumenArtista='';
  wikiArtista.title='Consultar biografía y curiosidad de '+nombre;wikiArtista.setAttribute('aria-label','Consultar biografía de '+nombre);
  wikiArtista.addEventListener('click',async()=>{
   if(wikiArtista.disabled)return;wikiArtista.disabled=true;wikiArtista.textContent='…';
   let infoBox=caja.querySelector('.info-wikipedia');if(infoBox)infoBox.remove();
   const cargando=nodo('div','info-wikipedia','Buscando información en español…');caja.appendChild(cargando);
   try{
    const info=await consultarGemini('artista',nombre,'');
    cargando.remove();
    if(info.encontrado)mostrarInfoWikipedia(caja,info,'artista');
    else caja.appendChild(nodo('div','info-wikipedia',info.mensaje||'No se ha encontrado información sobre este artista.'));
   }finally{wikiArtista.disabled=false;wikiArtista.textContent='I';}
  });
  huecoWiki.appendChild(wikiArtista);cabecera.appendChild(huecoWiki);
  const botonesRanking=nodo('div','botones-ranking');
  const boton=nodo('button','boton-populares','⭐ Más populares (20)');
  boton.addEventListener('click',()=>cargarTop(nombre,caja,boton,'populares'));
  const botonRecientes=nodo('button','boton-recientes','🆕 Éxitos recientes (5)');
  botonRecientes.addEventListener('click',()=>cargarTop(nombre,caja,botonRecientes,'recientes'));
  const botonPublicaciones=nodo('button','boton-publicaciones','💿 Últimas publicaciones (singles)');
  botonPublicaciones.addEventListener('click',()=>cargarPublicacionesLoMejor(nombre,caja,botonPublicaciones));
  const botonFaltan=nodo('button','boton-faltan','🔎 Me faltan (5)');
  botonFaltan.addEventListener('click',()=>cargarTop(nombre,caja,botonFaltan,'faltan'));
  botonesRanking.append(botonFaltan,boton,botonRecientes,botonPublicaciones);
  cabecera.appendChild(botonesRanking);
  caja.appendChild(cabecera);
  const canciones=nodo('div','canciones-artista canciones-populares');
  canciones.hidden=true;
  const faltanZona=nodo('div','canciones-artista canciones-faltan');faltanZona.hidden=true;caja.appendChild(faltanZona);
  caja.appendChild(canciones);
  const recientes=nodo('div','canciones-artista canciones-recientes');
  recientes.hidden=true;
  caja.appendChild(recientes);
  const publicaciones=nodo('div','canciones-artista canciones-publicaciones');
  publicaciones.hidden=true;
  caja.appendChild(publicaciones);
  contenedor.appendChild(caja);
 }
 estado.textContent=filtrados.length+' artistas. Pulsa «Ver sus 20 canciones» para consultar su ranking.';for(const b of alfabetoLoMejor.querySelectorAll('button'))b.classList.toggle('activa',b.dataset.letra===inicialSeleccionada);
}
async function cargarPublicacionesLoMejor(nombre,caja,boton){
 const zona=caja.querySelector('.canciones-publicaciones');
 if(!zona)return;
 if(!zona.hidden&&zona.dataset.cargado==='1'){zona.hidden=true;boton.textContent='💿 Últimas publicaciones (singles)';return;}
 zona.hidden=false;
 if(zona.dataset.cargado==='1'){boton.textContent='Ocultar últimos singles';return;}
 zona.replaceChildren();boton.disabled=true;boton.textContent='Consultando publicaciones…';
 try{
  const r=await fetch('/api/publicaciones/'+encodeURIComponent(nombre)+'?solo_singles=1',{cache:'no-store'});
  const datos=await r.json();
  if(!r.ok)throw new Error(datos.error||'No se han podido cargar las publicaciones.');
  zona.appendChild(nodo('h3','','Últimos singles de '+(datos.artista||nombre)+' ('+(datos.total||0)+' registrados)'));
  const publicaciones=Array.isArray(datos.publicaciones)?datos.publicaciones:[];
  if(!publicaciones.length)zona.appendChild(nodo('p','mensaje-pista','No hay singles registrados para este artista.'));
  for(const p of publicaciones){
   const item=nodo('div','publicacion-mejor');
   const fila=nodo('div','pista');
   const detalle=nodo('div','');
   const tituloLinea=nodo('div','');
   const tituloPista=nodo('strong','pista-titulo',p.titulo||'Sin título');
   tituloLinea.appendChild(tituloPista);
   const info=nodo('button','boton-wikipedia','I');info.type='button';
   info.title='Consultar información sobre esta publicación';
   info.setAttribute('aria-label','Consultar información sobre '+(p.titulo||'esta publicación'));
   info.addEventListener('click',async()=>{
    if(info.disabled)return;info.disabled=true;info.textContent='…';
    try{
     const resumen=await consultarGemini('cancion',p.titulo||'',nombre);
     if(resumen.encontrado)mostrarInfoWikipedia(fila,resumen,'cancion');
     else{const aviso=nodo('div','info-wikipedia',resumen.mensaje||'No se ha encontrado información sobre esta publicación.');fila.insertAdjacentElement('afterend',aviso);}
    }finally{info.disabled=false;info.textContent='I';}
   });
   tituloLinea.appendChild(info);if(p.ya_tengo)tituloLinea.appendChild(insigniaYaTengo());detalle.appendChild(tituloLinea);
   const meta=[p.fecha,p.tipo].filter(Boolean).join(' · ');
   if(meta)detalle.appendChild(nodo('div','pista-meta',meta+' · Publicación de '+nombre));
   const acciones=nodo('div','acciones-pista');
   const muestra=nodo('button','boton-30','');muestra.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" width="17" height="17" focusable="false"><path d="M8 5.5v13l10-6.5z" fill="currentColor"/></svg><span>30 s</span>';
   muestra.title='Buscar una muestra de 30 segundos de esta publicación';
   muestra.addEventListener('click',async()=>{
    muestra.disabled=true;
    try{
     const r=await fetch('/api/publicaciones/preview?'+new URLSearchParams({artista:nombre,titulo:p.titulo||''}),{cache:'no-store'});
     const d=await r.json();
     if(!r.ok||!d.preview)throw new Error(d.error||'No hay una muestra de 30 segundos disponible para esta publicación.');
     reproducir({preview:d.preview,titulo:d.titulo||p.titulo,artista:nombre},muestra);
    }catch(e){estado.textContent=e.message||'No se ha podido obtener la muestra.';muestra.disabled=false;}
   });
   const mediahuman=nodo('button','boton-mediahuman','');mediahuman.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" width="21" height="21" focusable="false"><path d="M12 3v11m-5-5 5 5 5-5M4 17v3h16v-3" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
   mediahuman.title='Buscar enlace para MediaHuman';mediahuman.setAttribute('aria-label','Descargar con MediaHuman');
   mediahuman.addEventListener('click',()=>buscarYouTube({titulo:p.titulo||'',artista:nombre},'mediahuman'));
   const youtube=nodo('button','boton-youtube','');youtube.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" focusable="false"><path d="M8 5.5v13l10-6.5z" fill="currentColor"/></svg>';
   youtube.title='Abrir opciones de YouTube';youtube.setAttribute('aria-label','YouTube');
   youtube.addEventListener('click',()=>buscarYouTube({titulo:p.titulo||'',artista:nombre},'youtube'));
   acciones.append(muestra,mediahuman,youtube);fila.append(detalle,acciones);item.appendChild(fila);zona.appendChild(item);
  }
  zona.appendChild(botonMinimizar(zona,boton,'💿 Últimas publicaciones (singles)',caja));
  zona.dataset.cargado='1';boton.textContent='Ocultar últimos singles';
 }catch(e){
  zona.appendChild(nodo('p','mensaje-pista',e.message||'No se han podido cargar las publicaciones.'));
  boton.textContent='Reintentar últimos singles';
 }finally{boton.disabled=false;}
}
async function cargarTop(nombre,caja,boton,tipo='populares'){
 const recientes=tipo==='recientes',faltan=tipo==='faltan';
 const zona=caja.querySelector(faltan?'.canciones-faltan':(recientes?'.canciones-recientes':'.canciones-populares'));
 const etiqueta=faltan?'🔎 Me faltan (5)':(recientes?'🆕 Éxitos recientes (5)':'⭐ Más populares (20)');
 const etiquetaOcultar=faltan?'Ocultar lo que me falta':(recientes?'Ocultar éxitos recientes':'Ocultar canciones populares');
 const etiquetaReintentar=faltan?'Reintentar lo que me falta':(recientes?'Reintentar éxitos recientes':'Reintentar canciones populares');
 if(!zona.hidden&&boton.dataset.error!=='1'){zona.hidden=true;boton.textContent=etiqueta;return;}
 zona.hidden=false;
 if(zona.dataset.cargado==='1'){boton.textContent=etiquetaOcultar;return;}
 zona.replaceChildren();boton.disabled=true;boton.textContent='Consultando Deezer…';
 const controlador=new AbortController();
 const limite=setTimeout(()=>controlador.abort(),30000);
 let correcto=false;
 try{
  const parametros=new URLSearchParams({artista:nombre,tipo:faltan?'populares':tipo});
  const r=await fetch('/api/lo-mejor?'+parametros.toString(),{cache:'no-store',signal:controlador.signal});
  let d;
  try{d=await r.json();}catch(_){throw new Error('La consulta musical ha devuelto una respuesta no válida. Inténtalo de nuevo.');}
  if(!r.ok)throw new Error(d.error||'No se ha podido cargar el ranking.');
  if(!Array.isArray(d.canciones)||!d.canciones.length)throw new Error('Deezer no ha devuelto canciones para este artista.');
  if(faltan){d.canciones=d.canciones.filter(c=>!c.ya_tengo).slice(0,5);}
  zona.appendChild(selectorArtista(nombre,d,caja,tipo,boton));
  if(faltan&&!d.canciones.length)zona.appendChild(nodo('p','mensaje-pista','Ya tienes las canciones más populares de este artista.'));
  let posicion=0;
  for(const pista of d.canciones){
   posicion++;
   const fila=nodo('div','pista');
   const detalle=nodo('div','');
   const tituloPista=nodo('span','pista-titulo',pista.titulo);
   const tituloLinea=nodo('div','');tituloLinea.appendChild(tituloPista);detalle.appendChild(tituloLinea);
   if(!recientes){const num=nodo('span','mr-pos'+(posicion<=3?' mr-pos-top':''),String(posicion));num.title='Puesto '+posicion+' por popularidad';tituloLinea.insertBefore(num,tituloPista);}
   const wiki=nodo('button','boton-wikipedia','G');wiki.type='button';
   wiki.dataset.resumenTipo='cancion';wiki.dataset.resumenNombre=pista.titulo;wiki.dataset.resumenArtista=pista.artista;
   wiki.title='Consultar información de '+pista.titulo+' de '+pista.artista;
   wiki.setAttribute('aria-label','Consultar información sobre '+pista.titulo+' de '+pista.artista);
   wiki.addEventListener('click',async()=>{
    if(wiki.disabled)return;wiki.disabled=true;wiki.textContent='…';
    let infoBox=fila.querySelector('.info-wikipedia');if(infoBox)infoBox.remove();
    const cargando=nodo('div','info-wikipedia','Buscando información de la canción…');fila.insertAdjacentElement('afterend',cargando);
    try{
     const info=await consultarGemini('cancion',pista.titulo,pista.artista);
     cargando.remove();
     if(info.encontrado)mostrarInfoWikipedia(fila,info,'cancion');
     else fila.insertAdjacentElement('afterend',nodo('div','info-wikipedia',info.mensaje||'No se ha encontrado información sobre esta canción.'));
    }finally{wiki.disabled=false;wiki.textContent='I';}
   });
   tituloLinea.appendChild(wiki);if(pista.ya_tengo)tituloLinea.appendChild(insigniaYaTengo());
   const descripcion=recientes?'Lanzamiento reciente (Deezer + Apple/iTunes)':'Popularidad según '+(d.fuente||'Deezer');
   detalle.appendChild(nodo('div','pista-meta',(pista.fecha||pista.anio||'Fecha no disponible')+' · '+pista.artista+' · '+descripcion+(pista.album?' · '+pista.album:'')));
   const acciones=nodo('div','acciones-pista');
   const muestra=nodo('button','boton-30','');muestra.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" width="17" height="17" focusable="false"><path d="M8 5.5v13l10-6.5z" fill="currentColor"/></svg><span>30 s</span>';
   muestra.title=pista.preview?'Reproducir muestra de 30 segundos':'Muestra de 30 segundos no disponible';
   muestra.disabled=!pista.preview;
   muestra.addEventListener('click',()=>reproducir(pista,muestra));
   const mediahuman=nodo('button','boton-mediahuman','');mediahuman.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" width="21" height="21" focusable="false"><path d="M12 3v11m-5-5 5 5 5-5M4 17v3h16v-3" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
   mediahuman.title='Buscar enlace para MediaHuman';
   mediahuman.setAttribute('aria-label','MediaHuman');
   mediahuman.addEventListener('click',()=>buscarYouTube(pista,'mediahuman'));
   const youtube=nodo('button','boton-youtube','');youtube.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" focusable="false"><path d="M8 5.5v13l10-6.5z" fill="currentColor"/></svg>';
   youtube.title='Abrir opciones de YouTube';
   youtube.setAttribute('aria-label','YouTube');
   youtube.addEventListener('click',()=>buscarYouTube(pista,'youtube'));
   acciones.append(muestra,mediahuman,youtube);fila.append(detalle,acciones);zona.appendChild(fila);
  }
  zona.appendChild(botonMinimizar(zona,boton,etiqueta,caja));
  zona.dataset.cargado='1';
  zona.dataset.error='0';
  correcto=true;
 }catch(e){
  zona.dataset.error='1';
  const mensaje=e.name==='AbortError'?'Deezer está tardando demasiado en responder. Inténtalo otra vez.':(e.message||'Error al consultar Deezer.');
  zona.appendChild(nodo('div','mensaje-pista',mensaje));
  boton.textContent=etiquetaReintentar;
 }finally{
  clearTimeout(limite);boton.disabled=false;
  if(correcto)boton.textContent=etiquetaOcultar;
 }
}
function reproducir(pista,boton){
 if(audioActivo){audioActivo.pause();audioActivo.currentTime=0;audioActivo=null;}
 if(temporizador)clearTimeout(temporizador);
 const audio=new Audio();audio.preload='none';audio.dataset.titulo=pista.titulo||'';audio.dataset.artista=pista.artista||'';audio.src=pista.preview;audioActivo=audio;
 boton.disabled=true;audio.play().then(()=>{
  temporizador=setTimeout(()=>{if(audioActivo===audio){audio.pause();audio.currentTime=0;audioActivo=null;}boton.disabled=false;},30000);
 }).catch(()=>{boton.disabled=false;estado.textContent='No se ha podido reproducir la muestra de esta canción.';});
 audio.addEventListener('ended',()=>{if(temporizador)clearTimeout(temporizador);boton.disabled=false;if(audioActivo===audio)audioActivo=null;},{once:true});
}
async function buscarYouTube(pista,modo='mediahuman'){
 if(modo==='full'){
  modal.hidden=false;resultadosYoutube.replaceChildren();reproductorCompleto.replaceChildren();document.getElementById('titulo-modal-youtube').textContent='Audio completo';estadoYoutube.textContent='Buscando una versión de audio en Audius…';
  try{
   const r=await fetch('/api/audius/buscar?'+new URLSearchParams({titulo:pista.titulo,artista:pista.artista})),d=await r.json();
   if(!r.ok)throw new Error(d.error||'No se ha podido buscar en Audius.');
   const p=(d.resultados||[])[0];if(!p)throw new Error('Audius no ha encontrado una coincidencia para esta canción.');
   const texto=nodo('p','','Audio de Audius: '+p.titulo+' · '+p.artista);reproductorCompleto.appendChild(texto);
   const audio=document.createElement('audio');audio.controls=true;audio.preload='none';audio.src=p.streamUrl;audio.style.width='100%';reproductorCompleto.appendChild(audio);
   if(p.url){const a=nodo('a','','Abrir pista en Audius');a.href=p.url;a.target='_blank';a.rel='noopener noreferrer';reproductorCompleto.appendChild(a);}
   estadoYoutube.textContent='Encontrada una pista en Audius. Pulsa reproducir si el audio no empieza automáticamente.';
   try{await audio.play();}catch(e){}
  }catch(e){estadoYoutube.textContent=e.message||'No se ha podido encontrar audio en Audius.';const a=nodo('a','','Buscar esta canción en Audius');a.href='https://audius.co/search/'+encodeURIComponent(pista.artista+' '+pista.titulo);a.target='_blank';a.rel='noopener noreferrer';resultadosYoutube.appendChild(a);}
  return;
 }
 modal.hidden=false;resultadosYoutube.replaceChildren();reproductorCompleto.replaceChildren();
 estadoYoutube.textContent='Buscando versiones disponibles…';
 try{
  const r=await fetch('/api/youtube/buscar?'+new URLSearchParams({titulo:pista.titulo,artista:pista.artista}));
  const d=await r.json();if(!r.ok)throw new Error(d.error||'No se encontraron vídeos.');
  if(modo==='full'){
   const video=(d.resultados||[])[0];
   if(!video){estadoYoutube.textContent='No se encontró una versión para reproducir.';return;}
   const match=String(video.url||'').match(/[?&]v=([^&]+)/);
   if(!match){estadoYoutube.textContent='No se pudo identificar el vídeo.';return;}
   document.getElementById('titulo-modal-youtube').textContent='Reproduciendo canción completa';
   const iframe=document.createElement('iframe');iframe.className='reproductor-completo';iframe.title='Reproductor de canción completa';
   iframe.src='https://www.youtube-nocookie.com/embed/'+encodeURIComponent(match[1])+'?autoplay=1&rel=0';
   iframe.allow='autoplay; encrypted-media; picture-in-picture; fullscreen';iframe.allowFullscreen=true;
   reproductorCompleto.replaceChildren(iframe);
   estadoYoutube.textContent='Reproduciendo automáticamente: '+(video.titulo||pista.titulo)+' · '+(video.canal||pista.artista)+'.';
   return;
  }
  if(modo==='mediahuman')estadoYoutube.textContent='Elige una versión para copiar su enlace y pegarlo en MediaHuman.';
  else estadoYoutube.textContent='Elige una versión para abrirla en YouTube.';
  const pv=window.mrPestanasVideos?window.mrPestanasVideos(resultadosYoutube,d):{lista:d.resultados||[],panel:()=>resultadosYoutube};
  for(const video of pv.lista){
   const b=nodo('button','resultado-youtube');
   b.appendChild(nodo('strong','',video.titulo));b.appendChild(nodo('span','',video.canal));
   b.addEventListener('click',async()=>{
    if(modo==='youtube'){
     window.open(video.url,'_blank','noopener,noreferrer');
    }else if(modo==='full'){
     const match=video.url.match(/[?&]v=([^&]+)/);
     if(!match){estadoYoutube.textContent='No se pudo obtener el identificador del vídeo.';return;}
     reproductorCompleto.replaceChildren();
     const iframe=document.createElement('iframe');
     iframe.className='reproductor-completo';iframe.title='Reproductor de canción completa';
     iframe.src='https://www.youtube-nocookie.com/embed/'+encodeURIComponent(match[1])+'?autoplay=1&rel=0';
     iframe.allow='autoplay; encrypted-media; picture-in-picture; fullscreen';
     iframe.allowFullscreen=true;
     reproductorCompleto.appendChild(iframe);
     estadoYoutube.textContent='Reproduciendo dentro de Mi Radar Musical si el vídeo permite reproducción integrada.';
    }else{
     try{await navigator.clipboard.writeText(video.url);estadoYoutube.textContent='Enlace copiado. Pégalo en MediaHuman.';b.appendChild(nodo('span','','✓ Enlace copiado'));}
     catch(e){window.prompt('Copia el enlace para MediaHuman:',video.url);}
    }
   });
   pv.panel(video).appendChild(b);
  }
 }catch(e){estadoYoutube.textContent=e.message||'No se pudo buscar en YouTube.';}
}
document.getElementById('cerrar-modal').addEventListener('click',()=>modal.hidden=true);
modal.addEventListener('click',e=>{if(e.target===modal)modal.hidden=true;});
document.addEventListener('keydown',e=>{if(e.key==='Escape')modal.hidden=true;});
buscar.addEventListener('input',mostrarArtistas);
fetch('/api/artistas',{cache:'no-store'}).then(r=>{if(!r.ok)throw new Error();return r.json();}).then(datos=>{artistas=datos;artistasBase=artistas;mostrarArtistas();}).catch(()=>{estado.textContent='No se ha podido cargar la lista de artistas.';});
</script></body></html>"""


@app.get("/api/lo-mejor/artistas")
def api_lo_mejor_artistas():
    """Devuelve los 40 artistas con más canciones distintas en la colección local."""
    ruta = BASE / "mi_musica.json"
    try:
        biblioteca = _biblioteca_completa()
    except (OSError, json.JSONDecodeError):
        return jsonify({"error": "No se ha podido leer tu colección musical."}), 500
    grupos = {}
    vistos = set()
    for pista in biblioteca if isinstance(biblioteca, list) else []:
        artista = str(pista.get("artista") or "").strip()
        titulo = str(pista.get("titulo") or "").strip()
        if not artista or not titulo:
            continue
        clave_artista = normalizar_texto(artista)
        clave_pista = (clave_artista, normalizar_texto(titulo))
        if clave_pista in vistos:
            continue
        vistos.add(clave_pista)
        if clave_artista not in grupos:
            grupos[clave_artista] = {"NombreOriginal": artista, "NombreNormalizado": artista, "cancionesEnColeccion": 0}
        grupos[clave_artista]["cancionesEnColeccion"] += 1
    top = sorted(grupos.values(), key=lambda a: (-a["cancionesEnColeccion"], a["NombreOriginal"].casefold()))[:40]
    return jsonify(top)



# ---------- Ajustes pequeños (p. ej. qué artista de Deezer es el correcto) ----------
_RUTA_AJUSTES = BASE / "mr_ajustes.json"
_CANDADO_AJUSTES = threading.Lock()
_cache_ajustes = {"t": 0.0, "datos": None}


def _ajustes_todos():
    """Devuelve el diccionario de ajustes (se guarda en la base de datos si existe; si no, en un archivo)."""
    ahora = time.time()
    if _cache_ajustes["datos"] is not None and ahora - _cache_ajustes["t"] < 60:
        return _cache_ajustes["datos"]
    datos = {}
    try:
        if _url_bd_recomendaciones():
            import psycopg
            with psycopg.connect(_url_bd_recomendaciones(), connect_timeout=10) as conexion:
                with conexion.cursor() as cursor:
                    cursor.execute("CREATE TABLE IF NOT EXISTS mr_ajustes (clave TEXT PRIMARY KEY, valor JSONB NOT NULL, actualizado TIMESTAMPTZ NOT NULL DEFAULT NOW())")
                    cursor.execute("SELECT clave, valor FROM mr_ajustes")
                    for clave, valor in cursor.fetchall():
                        if isinstance(valor, str):
                            try:
                                valor = json.loads(valor)
                            except json.JSONDecodeError:
                                continue
                        datos[clave] = valor
        else:
            leido = json.loads(_RUTA_AJUSTES.read_text(encoding="utf-8"))
            datos = leido if isinstance(leido, dict) else {}
    except Exception:
        datos = _cache_ajustes["datos"] if _cache_ajustes["datos"] is not None else {}
    _cache_ajustes["t"] = ahora
    _cache_ajustes["datos"] = datos
    return datos


def _ajuste_leer(clave, defecto=None):
    with _CANDADO_AJUSTES:
        return _ajustes_todos().get(clave, defecto)


def _ajuste_escribir(clave, valor):
    """Guarda un ajuste; con valor None lo borra."""
    with _CANDADO_AJUSTES:
        if _url_bd_recomendaciones():
            import psycopg
            with psycopg.connect(_url_bd_recomendaciones(), connect_timeout=10) as conexion:
                with conexion.cursor() as cursor:
                    cursor.execute("CREATE TABLE IF NOT EXISTS mr_ajustes (clave TEXT PRIMARY KEY, valor JSONB NOT NULL, actualizado TIMESTAMPTZ NOT NULL DEFAULT NOW())")
                    if valor is None:
                        cursor.execute("DELETE FROM mr_ajustes WHERE clave = %s", (clave,))
                    else:
                        cursor.execute(
                            "INSERT INTO mr_ajustes (clave, valor) VALUES (%s, %s::jsonb) "
                            "ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor, actualizado = NOW()",
                            (clave, json.dumps(valor, ensure_ascii=False)))
        else:
            try:
                actuales = json.loads(_RUTA_AJUSTES.read_text(encoding="utf-8"))
                if not isinstance(actuales, dict):
                    actuales = {}
            except (OSError, json.JSONDecodeError):
                actuales = {}
            if valor is None:
                actuales.pop(clave, None)
            else:
                actuales[clave] = valor
            temporal = _RUTA_AJUSTES.with_suffix(".tmp")
            temporal.write_text(json.dumps(actuales, ensure_ascii=False, indent=2), encoding="utf-8")
            temporal.replace(_RUTA_AJUSTES)
        _cache_ajustes["datos"] = None
        _cache_ajustes["t"] = 0.0


_CACHE_EXTERNA = {}
_CACHE_EXTERNA_SEGUNDOS = 12 * 3600
_CANDADO_GUSTOS = threading.Lock()


def _registrar_gustos(canciones):
    """Guarda para siempre las canciones que guardas: siguen contando como gusto aunque luego las borres."""
    nuevas = [
        {"artista": str(c.get("artista") or "")[:200], "titulo": str(c.get("titulo") or "")[:200]}
        for c in canciones if isinstance(c, dict) and c.get("artista") and c.get("titulo")
    ]
    if not nuevas:
        return
    with _CANDADO_GUSTOS:
        actuales = _ajuste_leer("historial_gustos", [])
        actuales = [g for g in actuales if isinstance(g, dict)] if isinstance(actuales, list) else []
        vistas = {_llave_voto(g.get("artista"), g.get("titulo")) for g in actuales}
        cambiado = False
        for cancion in nuevas:
            llave = _llave_voto(cancion["artista"], cancion["titulo"])
            if llave not in vistas:
                actuales.append(cancion)
                vistas.add(llave)
                cambiado = True
        if cambiado:
            _ajuste_escribir("historial_gustos", actuales[-3000:])


GENEROS_PERMITIDOS = [
    "Pop", "Rock", "Pop Rock", "R&B", "Rumba / Flamenco", "Fusión / Mestizaje", "Urbana", "Dance",
    "Musical / BSO", "Chill / Acústico", "Autor / Raíz", "Flamenco Pop", "Latina", "Disco",
    "Flamenco de Autor", "Dance Pop", "Tropical",
]
_CANDADO_EXTRAS = threading.Lock()


def _biblioteca_completa():
    """mi_musica.json (la genera tu PC) + las canciones que has marcado a mano como «ya la tengo»."""
    with (BASE / "mi_musica.json").open("r", encoding="utf-8") as archivo:
        base = json.load(archivo)
    if not isinstance(base, list):
        return base
    extras = _ajuste_leer("mi_musica_extra", [])
    if isinstance(extras, list) and extras:
        # Si la canción ya ha llegado al archivo de tu PC, no se duplica.
        ya_en_archivo = {
            (normalizar_texto(p.get("artista")), _clave_titulo_coleccion(p.get("titulo")))
            for p in base if isinstance(p, dict)
        }
        añadidas = []
        for e in extras:
            if not (isinstance(e, dict) and e.get("artista") and e.get("titulo")):
                continue
            llave_e = (normalizar_texto(e["artista"]), _clave_titulo_coleccion(e["titulo"]))
            if llave_e in ya_en_archivo:
                continue
            ya_en_archivo.add(llave_e)
            añadidas.append(e)
        base = list(base) + añadidas
    return base


def _artistas_radar_completos():
    """mi_radar_musical.csv + los artistas creados al marcar una canción como «ya la tengo»."""
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    extras = _ajuste_leer("artistas_extra", [])
    if isinstance(extras, list):
        conocidos = {normalizar_texto(f.get("NombreOriginal")) for f in filas}
        for extra in extras:
            if isinstance(extra, dict) and extra.get("NombreOriginal") and normalizar_texto(extra["NombreOriginal"]) not in conocidos:
                filas.append(dict(extra))
                conocidos.add(normalizar_texto(extra["NombreOriginal"]))
    return filas


def _marcar_como_tengo_lote(canciones):
    """Añade canciones a Mi música y, si hace falta, su artista a Cantantes. Devuelve (nuevas, artistas_nuevos)."""
    candidatas = []
    for c in canciones:
        if not isinstance(c, dict):
            continue
        titulo = re.sub(r"\s*\((?:19|20)\d{2}\)\s*$", "", str(c.get("titulo") or "").strip())[:200].strip()
        artista = str(c.get("artista") or "").strip()[:200]
        if not titulo or not artista:
            continue
        try:
            anio = int(c.get("anio") or 0)
        except (TypeError, ValueError):
            anio = 0
        if not 1900 <= anio <= 2100:
            anio = 0
        genero = str(c.get("genero") or "").strip()
        if genero not in GENEROS_PERMITIDOS:
            genero = ""
        candidatas.append({"artista": artista, "titulo": titulo, "anio": anio, "genero": genero, "manual": True})
    if not candidatas:
        return 0, []
    with _CANDADO_EXTRAS:
        extras = _ajuste_leer("mi_musica_extra", [])
        extras = [e for e in extras if isinstance(e, dict)] if isinstance(extras, list) else []
        vistos = set()
        nuevas = []
        for c in candidatas:
            llave = (normalizar_texto(c["artista"]), _clave_titulo_coleccion(c["titulo"]))
            if llave in vistos or ya_en_coleccion(c["titulo"], c["artista"]):
                continue
            vistos.add(llave)
            nuevas.append(c)
        if not nuevas:
            return 0, []
        _ajuste_escribir("mi_musica_extra", (extras + nuevas)[-5000:])
        claves_radar = {normalizar_texto(f.get("NombreOriginal")) for f in _artistas_radar_completos()}
        artistas_nuevos = []
        for c in nuevas:
            clave_a = normalizar_texto(c["artista"])
            if clave_a not in claves_radar:
                claves_radar.add(clave_a)
                artistas_nuevos.append({
                    "NombreOriginal": c["artista"], "NombreNormalizado": c["artista"],
                    "Estado": "Vigilancia activa", "Observaciones": "Añadido al guardar una canción"})
        if artistas_nuevos:
            guardados = _ajuste_leer("artistas_extra", [])
            guardados = [a for a in guardados if isinstance(a, dict)] if isinstance(guardados, list) else []
            _ajuste_escribir("artistas_extra", (guardados + artistas_nuevos)[-2000:])
    return len(nuevas), artistas_nuevos


_migracion_guardadas = {"hecha": False, "intentos": 0}


@app.before_request
def _migrar_guardadas_una_vez():
    """La primera vez, lo que ya estaba en Guardadas pasa a contar como «ya la tengo» (máx. 3 intentos)."""
    if _migracion_guardadas["hecha"] or _migracion_guardadas["intentos"] >= 3:
        return None
    _migracion_guardadas["intentos"] += 1
    try:
        if not _ajuste_leer("guardadas_migradas", False):
            with _CANDADO_GUARDADAS_RECOMENDACIONES:
                actuales = list(_leer_guardadas_recomendaciones().get("canciones", []))
            _marcar_como_tengo_lote(actuales)
            _ajuste_escribir("guardadas_migradas", True)
        _migracion_guardadas["hecha"] = True
    except Exception:
        pass
    return None


def _ajustes_con_prefijo(prefijo):
    with _CANDADO_AJUSTES:
        return {k[len(prefijo):]: v for k, v in _ajustes_todos().items() if k.startswith(prefijo) and isinstance(v, dict)}


def _llave_voto(artista, titulo):
    return normalizar_texto(artista) + "|" + normalizar_texto(titulo)


def _votos_recomendaciones():
    """{llave artista|título: {"v": 1 o -1, "artista":..., "titulo":...}}"""
    return _ajustes_con_prefijo("voto:")


# Memoria de los rankings de Cantantes: evita preguntar a Deezer/iTunes/Last.fm cada vez.
_CACHE_LO_MEJOR = {}
_CACHE_LO_MEJOR_SEGUNDOS = 6 * 3600
_CANDADO_CACHE_LO_MEJOR = threading.Lock()


def _vaciar_cache_lo_mejor(nombre):
    clave_nombre = normalizar_texto(nombre)
    with _CANDADO_CACHE_LO_MEJOR:
        for clave in [k for k in _CACHE_LO_MEJOR if k[0] == clave_nombre]:
            _CACHE_LO_MEJOR.pop(clave, None)


def _calcular_lo_mejor(forzado_id=""):
    nombre_solicitado = (request.args.get("artista") or "").strip()
    tipo = (request.args.get("tipo") or "populares").strip().lower()
    if not nombre_solicitado:
        return jsonify({"error": "Falta el nombre del artista."}), 400
    if tipo not in ("populares", "recientes"):
        return jsonify({"error": "Tipo de ranking no válido."}), 400

    try:
        if forzado_id:
            # El usuario ha indicado a mano qué artista de Deezer es el correcto.
            peticion_artista = Request(
                "https://api.deezer.com/artist/" + str(int(forzado_id)),
                headers={"User-Agent": "MiRadarMusical/1.0"}
            )
            with urlopen(peticion_artista, timeout=4) as respuesta:
                mejor = json.loads(respuesta.read().decode("utf-8"))
            if mejor.get("error") or not mejor.get("id"):
                raise ValueError("Deezer no reconoce el artista elegido.")
            objetivo = normalizar_texto(nombre_solicitado)
        else:
            parametros = urlencode({"q": nombre_solicitado, "limit": 10})
            peticion = Request(
                "https://api.deezer.com/search/artist?" + parametros,
                headers={"User-Agent": "MiRadarMusical/1.0"}
            )
            with urlopen(peticion, timeout=4) as respuesta:
                datos = json.loads(respuesta.read().decode("utf-8"))
            if datos.get("error"):
                raise ValueError("Deezer no ha permitido consultar su catálogo.")

            candidatos = datos.get("data", [])
            objetivo = normalizar_texto(nombre_solicitado)
            mejor = None
            puntuacion_mejor = 0.0
            for candidato in candidatos:
                nombre = candidato.get("name") or ""
                puntuacion = difflib.SequenceMatcher(
                    None, objetivo, normalizar_texto(nombre)
                ).ratio()
                if puntuacion > puntuacion_mejor:
                    puntuacion_mejor = puntuacion
                    mejor = candidato

            if not mejor or puntuacion_mejor < 0.86:
                return jsonify({
                    "error": "No he encontrado una coincidencia suficientemente segura para este artista en Deezer."
                }), 404

            # Preferir coincidencia exacta del artista al resolver el nombre solicitado.
            # Si hay varios artistas con exactamente el mismo nombre (p. ej. «El Barrio»),
            # elegir el que más seguidores tiene en Deezer, no simplemente el primero de la lista.
            iguales = [c for c in candidatos if normalizar_texto(c.get("name", "")) == objetivo]
            coincidencia_exacta = max(iguales, key=lambda c: int(c.get("nb_fan") or 0)) if iguales else None
            if coincidencia_exacta:
                mejor = coincidencia_exacta

        nombre_deezer = mejor.get("name", nombre_solicitado)
        pistas_top = []
        # El endpoint /top puede devolver error o lista vacía según artista/región.
        # En ambos casos, pasar a búsqueda de pistas en vez de abortar toda la ficha.
        url_top = "https://api.deezer.com/artist/" + str(int(mejor["id"])) + "/top?" + urlencode({"limit": 50})
        try:
            peticion_top = Request(url_top, headers={"User-Agent": "MiRadarMusical/1.0"})
            with urlopen(peticion_top, timeout=3) as respuesta:
                datos_top = json.loads(respuesta.read().decode("utf-8"))
            if not datos_top.get("error"):
                pistas_top = (datos_top.get("data") or [])
        except Exception:
            # El fallback de búsqueda libre puede seguir funcionando aunque falle /top.
            pistas_top = []

        if len(pistas_top) < 10:
            # /top a veces devuelve muy pocas canciones; se completa con la búsqueda libre.
            # No usar el filtro avanzado artist:"...": puede devolver falsos vacíos.
            consulta_pistas = urlencode({"q": nombre_deezer, "limit": 100})
            peticion_pistas = Request(
                "https://api.deezer.com/search/track?" + consulta_pistas,
                headers={"User-Agent": "MiRadarMusical/1.0"}
            )
            try:
                with urlopen(peticion_pistas, timeout=3) as respuesta:
                    datos_pistas = json.loads(respuesta.read().decode("utf-8"))
                if datos_pistas.get("error"):
                    raise ValueError("Deezer no ha permitido buscar canciones de este artista.")
            except Exception:
                if not pistas_top:
                    raise
                datos_pistas = {"data": []}

            pistas_busqueda = datos_pistas.get("data") or []
            objetivo_artista = normalizar_texto(nombre_deezer)
            id_artista = str(mejor.get("id", ""))
            def _es_del_artista(pista):
                # Si Deezer da el id del artista, manda el id (varios artistas pueden llamarse igual).
                id_pista = str((pista.get("artist") or {}).get("id", ""))
                if id_artista and id_pista:
                    return id_pista == id_artista
                return normalizar_texto((pista.get("artist") or {}).get("name", "")) == objetivo_artista
            propias = [pista for pista in pistas_busqueda if _es_del_artista(pista)]
            ids_ya = {str(p.get("id")) for p in pistas_top}
            pistas_top = list(pistas_top) + [p for p in propias if str(p.get("id")) not in ids_ya]
            pistas_top.sort(key=lambda pista: int(pista.get("rank") or 0), reverse=True)
            pistas_top = pistas_top[:50]

        biblioteca = []
        try:
            biblioteca = _biblioteca_completa()
        except (OSError, json.JSONDecodeError):
            biblioteca = []
        anios_locales = {}
        for local in biblioteca if isinstance(biblioteca, list) else []:
            if normalizar_texto(local.get("artista")) == normalizar_texto(nombre_deezer):
                anio_local = local.get("anio")
                if anio_local:
                    anios_locales[normalizar_texto(local.get("titulo"))] = anio_local

        canciones = []
        vistos = set()
        for pista in pistas_top:
            titulo = pista.get("title") or "Sin título"
            clave_titulo = normalizar_texto(titulo)
            if clave_titulo in vistos:
                continue
            vistos.add(clave_titulo)
            artista_pista = (pista.get("artist") or {}).get("name") or mejor.get("name", nombre_solicitado)
            album = pista.get("album") or {}
            fecha = str(pista.get("release_date") or album.get("release_date") or "")
            anio = fecha[:4] if len(fecha) >= 4 and fecha[:4].isdigit() else anios_locales.get(clave_titulo)
            canciones.append({
                "titulo": titulo,
                "artista": artista_pista,
                "album": album.get("title") or "",
                "preview": pista.get("preview") or "",
                "url": pista.get("link") or "",
                "rank": pista.get("rank"),
                "anio": anio,
                "fecha": fecha[:10] if len(fecha) >= 4 and fecha[:4].isdigit() else ""
            })

        # Para «Más populares», combinar el ranking de Deezer con Last.fm cuando
        # exista LASTFM_API_KEY. Apple/iTunes se reserva para verificar fechas,
        # porque su endpoint de búsqueda no publica un ranking de popularidad por artista.
        lastfm_usado = False
        if tipo == "populares":
            clave_lastfm = (os.environ.get("LASTFM_API_KEY") or "").strip()
            if clave_lastfm:
                try:
                    parametros_lastfm = urlencode({
                        "method": "artist.gettoptracks", "artist": nombre_deezer,
                        "api_key": clave_lastfm, "format": "json", "limit": 50
                    })
                    datos_lastfm = consultar(
                        "https://ws.audioscrobbler.com/2.0/?" + parametros_lastfm,
                        timeout=5
                    )
                    pistas_lastfm = ((datos_lastfm.get("toptracks") or {}).get("track") or [])
                    if isinstance(pistas_lastfm, dict):
                        pistas_lastfm = [pistas_lastfm]
                    if pistas_lastfm:
                        canciones.sort(key=lambda c: int(c.get("rank") or 0), reverse=True)
                        por_titulo = {}
                        for posicion, cancion in enumerate(canciones):
                            llave = normalizar_texto(cancion.get("titulo"))
                            cancion["_pos_deezer"] = posicion
                            cancion["_pos_lastfm"] = None
                            por_titulo.setdefault(llave, cancion)
                        for posicion, pista_lastfm in enumerate(pistas_lastfm):
                            titulo_lastfm = str(pista_lastfm.get("name") or "").strip()
                            llave = normalizar_texto(titulo_lastfm)
                            if not llave:
                                continue
                            existente = por_titulo.get(llave)
                            if existente:
                                existente["_pos_lastfm"] = posicion
                                continue
                            artista_lastfm = pista_lastfm.get("artist") or {}
                            if isinstance(artista_lastfm, dict):
                                artista_lastfm = artista_lastfm.get("name") or nombre_deezer
                            canciones.append({
                                "titulo": titulo_lastfm,
                                "artista": str(artista_lastfm or nombre_deezer),
                                "album": "",
                                "preview": "",
                                "url": str(pista_lastfm.get("url") or ""),
                                "rank": 0,
                                "anio": anios_locales.get(llave),
                                "fecha": "",
                                "_pos_deezer": None,
                                "_pos_lastfm": posicion
                            })
                            por_titulo[llave] = canciones[-1]
                        for cancion in canciones:
                            posicion_deezer = cancion.get("_pos_deezer")
                            posicion_lastfm = cancion.get("_pos_lastfm")
                            puntuacion = 0.0
                            if posicion_deezer is not None:
                                puntuacion += 1.0 / (60 + posicion_deezer)
                            if posicion_lastfm is not None:
                                puntuacion += 1.0 / (60 + posicion_lastfm)
                            cancion["_puntuacion_fuentes"] = puntuacion
                        canciones.sort(key=lambda c: c.get("_puntuacion_fuentes", 0), reverse=True)
                        lastfm_usado = True
                except Exception as error_lastfm:
                    app.logger.info("Last.fm no pudo completar el ranking de %s: %s", nombre_deezer, error_lastfm)

        # Apple/iTunes completa fechas exactas cuando Deezer no las ofrece.
        if not lastfm_usado:
            canciones.sort(key=lambda c: int(c.get("rank") or 0), reverse=True)

        def completar_fecha_apple(cancion):
            if cancion.get("fecha") and len(cancion["fecha"]) >= 10:
                return None
            artista_busqueda = str(cancion.get("artista") or nombre_deezer)
            titulo_busqueda = str(cancion.get("titulo") or "")
            if not artista_busqueda or not titulo_busqueda:
                return None
            parametros_apple = urlencode({
                "term": artista_busqueda + " " + titulo_busqueda,
                "country": "ES", "entity": "song", "limit": 10
            })
            try:
                peticion_apple = Request(
                    "https://itunes.apple.com/search?" + parametros_apple,
                    headers={"User-Agent": "MiRadarMusical/1.0"}
                )
                with urlopen(peticion_apple, timeout=4) as respuesta_apple:
                    catalogo = json.loads(respuesta_apple.read().decode("utf-8"))
                objetivo_artista = normalizar_texto(artista_busqueda)
                objetivo_titulo = normalizar_texto(titulo_busqueda)
                mejor_apple = None
                mejor_puntuacion = -1
                for item in catalogo.get("results") or []:
                    artista_apple = normalizar_texto(item.get("artistName"))
                    titulo_apple = normalizar_texto(item.get("trackName"))
                    if not artista_apple or not titulo_apple:
                        continue
                    puntuacion = (
                        4 if artista_apple == objetivo_artista else
                        2 if difflib.SequenceMatcher(None, objetivo_artista, artista_apple).ratio() >= 0.88 else 0
                    )
                    puntuacion += (
                        5 if titulo_apple == objetivo_titulo else
                        2 if difflib.SequenceMatcher(None, objetivo_titulo, titulo_apple).ratio() >= 0.85 else 0
                    )
                    if puntuacion > mejor_puntuacion:
                        mejor_apple, mejor_puntuacion = item, puntuacion
                if not mejor_apple or mejor_puntuacion < 7:
                    return None
                fecha_apple = str(mejor_apple.get("releaseDate") or "")[:10]
                if not re.match(r"^\d{4}(?:-\d{2}(?:-\d{2})?)?$", fecha_apple):
                    fecha_apple = ""
                return (
                    cancion, fecha_apple,
                    fecha_apple[:4] if fecha_apple else "",
                    str(mejor_apple.get("collectionName") or "")
                )
            except Exception as error_apple:
                app.logger.debug("Apple/iTunes no pudo completar la fecha de %s: %s", titulo_busqueda, error_apple)
                return None

        # Limitar la consulta extra a los 30 temas mejor clasificados y paralelizarla
        # para no convertir la carga de la lista en decenas de esperas consecutivas.
        pendientes_fecha = [c for c in canciones[:30] if len(str(c.get("fecha") or "")) < 10]
        if pendientes_fecha:
            with ThreadPoolExecutor(max_workers=6) as executor:
                tareas_fecha = [executor.submit(completar_fecha_apple, c) for c in pendientes_fecha]
                for tarea in as_completed(tareas_fecha):
                    resultado_fecha = tarea.result()
                    if not resultado_fecha:
                        continue
                    cancion_fecha, fecha_apple, anio_apple, album_apple = resultado_fecha
                    if fecha_apple:
                        cancion_fecha["fecha"] = fecha_apple
                        cancion_fecha["anio"] = anio_apple
                    if not cancion_fecha.get("album") and album_apple:
                        cancion_fecha["album"] = album_apple

        if tipo == "recientes":
            # Seleccionar primero los temas destacados que tengan año verificable
            # y priorizar el lanzamiento más reciente; el ranking de Deezer desempata.
            canciones = [
                c for c in canciones
                if str(c.get("anio") or "").isdigit() and len(str(c.get("anio"))) == 4
            ]
            canciones.sort(
                key=lambda c: (int(c.get("anio") or 0), int(c.get("rank") or 0)),
                reverse=True
            )
            canciones = canciones[:5]
            mensaje_vacio = "Deezer no ha devuelto temas destacados con fecha de lanzamiento identificable para este artista."
        else:
            # La puntuación combina posiciones de Deezer y Last.fm cuando ambas fuentes responden.
            canciones = canciones[:20]
            mensaje_vacio = "No se han encontrado canciones populares para este artista en las fuentes disponibles."

        if not canciones:
            return jsonify({"error": mensaje_vacio}), 502

        for cancion in canciones:
            for clave_interna in ("_pos_deezer", "_pos_lastfm", "_puntuacion_fuentes"):
                cancion.pop(clave_interna, None)
            cancion["ya_tengo"] = ya_en_coleccion(
                cancion.get("titulo"), nombre_solicitado, nombre_deezer, cancion.get("artista")
            )
        fuente_resultado = (
            "Deezer + Last.fm (ranking combinado) + Apple/iTunes (fechas cuando están disponibles)"
            if lastfm_usado else
            "Deezer (popularidad) + Apple/iTunes (fechas cuando están disponibles)"
        )
        return jsonify({
            "artista": mejor.get("name", nombre_solicitado),
            "deezer_id": mejor.get("id"),
            "seguidores": mejor.get("nb_fan"),
            "fuente": fuente_resultado,
            "tipo": tipo,
            "canciones": canciones
        })
    except Exception:
        return jsonify({
            "error": "No se ha podido consultar Deezer ahora mismo. Inténtalo de nuevo más tarde."
        }), 502


@app.get("/api/lo-mejor")
def api_lo_mejor():
    nombre_solicitado = (request.args.get("artista") or "").strip()
    tipo = (request.args.get("tipo") or "populares").strip().lower()
    if not nombre_solicitado or tipo not in ("populares", "recientes"):
        return _calcular_lo_mejor("")
    forzado = (request.args.get("deezer_id") or "").strip()
    if not forzado.isdigit():
        forzado = str(_ajuste_leer("artista_deezer:" + normalizar_texto(nombre_solicitado), "") or "")
        if not forzado.isdigit():
            forzado = ""
    clave = (normalizar_texto(nombre_solicitado), tipo, forzado)
    ahora = time.time()
    if request.args.get("refrescar") != "1":
        with _CANDADO_CACHE_LO_MEJOR:
            guardado = _CACHE_LO_MEJOR.get(clave)
        if guardado and ahora - guardado[0] < _CACHE_LO_MEJOR_SEGUNDOS:
            datos = json.loads(json.dumps(guardado[1]))
            for cancion in datos.get("canciones", []):
                cancion["ya_tengo"] = ya_en_coleccion(
                    cancion.get("titulo"), nombre_solicitado, datos.get("artista"), cancion.get("artista")
                )
            return jsonify(datos)
    respuesta = _calcular_lo_mejor(forzado)
    objeto, estado = (respuesta if isinstance(respuesta, tuple) else (respuesta, 200))
    if estado == 200:
        datos = objeto.get_json(silent=True)
        if isinstance(datos, dict) and datos.get("canciones"):
            with _CANDADO_CACHE_LO_MEJOR:
                if len(_CACHE_LO_MEJOR) > 300:
                    _CACHE_LO_MEJOR.clear()
                _CACHE_LO_MEJOR[clave] = (ahora, datos)
    return respuesta


@app.get("/api/lo-mejor/candidatos")
def api_lo_mejor_candidatos():
    """Artistas de Deezer con nombre parecido, con sus canciones destacadas, para elegir el correcto."""
    nombre = (request.args.get("artista") or "").strip()
    if not nombre:
        return jsonify({"error": "Falta el nombre del artista."}), 400
    try:
        peticion = Request(
            "https://api.deezer.com/search/artist?" + urlencode({"q": nombre, "limit": 15}),
            headers={"User-Agent": "MiRadarMusical/1.0"}
        )
        with urlopen(peticion, timeout=4) as respuesta:
            datos = json.loads(respuesta.read().decode("utf-8"))
        if datos.get("error"):
            raise ValueError("Deezer no responde.")
        objetivo = normalizar_texto(nombre)
        candidatos = [
            c for c in datos.get("data", [])
            if c.get("id") and difflib.SequenceMatcher(None, objetivo, normalizar_texto(c.get("name"))).ratio() >= 0.7
        ]
        candidatos.sort(key=lambda c: int(c.get("nb_fan") or 0), reverse=True)
        candidatos = candidatos[:6]

        def canciones_de(candidato):
            try:
                req = Request(
                    "https://api.deezer.com/artist/" + str(int(candidato["id"])) + "/top?limit=3",
                    headers={"User-Agent": "MiRadarMusical/1.0"}
                )
                with urlopen(req, timeout=3) as r:
                    top = json.loads(r.read().decode("utf-8"))
                return [str(p.get("title") or "") for p in (top.get("data") or [])][:3]
            except Exception:
                return []

        with ThreadPoolExecutor(max_workers=6) as ejecutor:
            tops = list(ejecutor.map(canciones_de, candidatos))
        fijado = str(_ajuste_leer("artista_deezer:" + objetivo, "") or "")
        return jsonify({
            "fijado": fijado if fijado.isdigit() else None,
            "candidatos": [
                {"id": c["id"], "nombre": c.get("name") or "", "seguidores": c.get("nb_fan"), "canciones": tops[i]}
                for i, c in enumerate(candidatos)
            ]
        })
    except Exception:
        return jsonify({"error": "No se ha podido consultar Deezer ahora mismo."}), 502


@app.post("/api/lo-mejor/artista-correcto")
def api_lo_mejor_artista_correcto():
    cuerpo = request.get_json(silent=True) or {}
    nombre = str(cuerpo.get("artista") or "").strip()[:200]
    identificador = str(cuerpo.get("deezer_id") or "").strip()
    if not nombre or (identificador and not identificador.isdigit()):
        return jsonify({"error": "Datos no válidos."}), 400
    try:
        _ajuste_escribir("artista_deezer:" + normalizar_texto(nombre), int(identificador) if identificador else None)
    except Exception:
        return jsonify({"error": "No se ha podido guardar la elección."}), 500
    _vaciar_cache_lo_mejor(nombre)
    return jsonify({"ok": True, "fijado": identificador or None})


@app.post("/api/ya-tengo")
def api_ya_tengo_lote():
    """Para un lote de canciones {titulo, artista}, dice cuáles ya están en Mi música."""
    cuerpo = request.get_json(silent=True) or {}
    lista = cuerpo.get("canciones")
    if not isinstance(lista, list) or len(lista) > 300:
        return jsonify({"error": "Lista no válida."}), 400
    return jsonify({"resultados": [
        bool(isinstance(c, dict) and ya_en_coleccion(c.get("titulo"), c.get("artista"))) for c in lista
    ]})


@app.get("/api/recomendaciones/guardadas/exportar")
def api_exportar_guardadas():
    """Descarga una copia de seguridad de las canciones guardadas."""
    with _CANDADO_GUARDADAS_RECOMENDACIONES:
        estado = _leer_guardadas_recomendaciones()
    cuerpo = json.dumps({"exportado": datetime.now().isoformat(timespec="seconds"),
                         "canciones": estado.get("canciones", [])}, ensure_ascii=False, indent=2)
    respuesta = app.response_class(cuerpo, mimetype="application/json")
    respuesta.headers["Content-Disposition"] = "attachment; filename=mi-radar-guardadas-" + date.today().isoformat() + ".json"
    return respuesta


@app.get("/recomendaciones")
def pagina_recomendaciones():
    return (BASE / "recomendaciones.html").read_text(encoding="utf-8")


# Las canciones guardadas se almacenan en el servidor para compartirlas entre móvil y ordenador.
_RUTA_GUARDADAS_RECOMENDACIONES = BASE / "recomendaciones_guardadas.json"
_CANDADO_GUARDADAS_RECOMENDACIONES = threading.Lock()


def _clave_guardada_recomendacion(cancion):
    return normalizar_texto(cancion.get("artista")) + "|" + normalizar_texto(cancion.get("titulo"))


def _url_bd_recomendaciones():
    return (os.environ.get("DATABASE_URL") or os.environ.get("RENDER_DATABASE_URL") or "").strip()


def _preparar_tablas_recomendaciones(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recomendaciones_guardadas (
            clave TEXT PRIMARY KEY,
            cancion JSONB NOT NULL,
            creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recomendaciones_guardadas_estado (
            id SMALLINT PRIMARY KEY CHECK (id = 1),
            inicializado BOOLEAN NOT NULL DEFAULT FALSE
        )
    """)
    cursor.execute("""
        INSERT INTO recomendaciones_guardadas_estado (id, inicializado)
        VALUES (1, FALSE) ON CONFLICT (id) DO NOTHING
    """)


def _fila_cancion_a_dict(valor):
    if isinstance(valor, str):
        try:
            valor = json.loads(valor)
        except json.JSONDecodeError:
            return None
    return valor if isinstance(valor, dict) else None


def _leer_guardadas_recomendaciones_bd():
    import psycopg
    with psycopg.connect(_url_bd_recomendaciones(), connect_timeout=10) as conexion:
        with conexion.cursor() as cursor:
            _preparar_tablas_recomendaciones(cursor)
            cursor.execute("SELECT inicializado FROM recomendaciones_guardadas_estado WHERE id = 1")
            fila_estado = cursor.fetchone()
            inicializado = bool(fila_estado and fila_estado[0])
            # Conserva los datos del antiguo JSON si aún existen al conectar la base de datos.
            if not inicializado:
                try:
                    antiguo = json.loads(_RUTA_GUARDADAS_RECOMENDACIONES.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    antiguo = {}
                antiguas = antiguo.get("canciones", []) if isinstance(antiguo, dict) else []
                if isinstance(antiguo, dict) and isinstance(antiguas, list) and antiguo.get("inicializado"):
                    for cancion in antiguas:
                        if isinstance(cancion, dict) and cancion.get("titulo") and cancion.get("artista"):
                            cursor.execute(
                                """INSERT INTO recomendaciones_guardadas (clave, cancion)
                                   VALUES (%s, %s::jsonb) ON CONFLICT (clave) DO NOTHING""",
                                (_clave_guardada_recomendacion(cancion), json.dumps(cancion, ensure_ascii=False))
                            )
                    cursor.execute("UPDATE recomendaciones_guardadas_estado SET inicializado = TRUE WHERE id = 1")
                    inicializado = True
            cursor.execute("SELECT cancion FROM recomendaciones_guardadas ORDER BY creado_en DESC")
            canciones = [_fila_cancion_a_dict(f[0]) for f in cursor.fetchall()]
            return {"inicializado": inicializado, "canciones": [c for c in canciones if c and c.get("titulo") and c.get("artista")]}


def _anadir_guardadas_recomendaciones_bd(nuevas):
    import psycopg
    with psycopg.connect(_url_bd_recomendaciones(), connect_timeout=10) as conexion:
        with conexion.cursor() as cursor:
            _preparar_tablas_recomendaciones(cursor)

            # Antes de marcar la base de datos como inicializada, importar cualquier
            # lista anterior guardada en JSON. De lo contrario, el primer POST puede
            # marcarla como inicializada y dejar fuera las canciones antiguas.
            cursor.execute("SELECT inicializado FROM recomendaciones_guardadas_estado WHERE id = 1")
            fila_estado = cursor.fetchone()
            if not (fila_estado and fila_estado[0]):
                try:
                    antiguo = json.loads(_RUTA_GUARDADAS_RECOMENDACIONES.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    antiguo = {}
                antiguas = antiguo.get("canciones", []) if isinstance(antiguo, dict) else []
                if isinstance(antiguo, dict) and antiguo.get("inicializado") and isinstance(antiguas, list):
                    for cancion_antigua in antiguas:
                        if isinstance(cancion_antigua, dict) and cancion_antigua.get("titulo") and cancion_antigua.get("artista"):
                            cursor.execute(
                                """INSERT INTO recomendaciones_guardadas (clave, cancion)
                                   VALUES (%s, %s::jsonb) ON CONFLICT (clave) DO NOTHING""",
                                (_clave_guardada_recomendacion(cancion_antigua),
                                 json.dumps(cancion_antigua, ensure_ascii=False))
                            )
                cursor.execute("UPDATE recomendaciones_guardadas_estado SET inicializado = TRUE WHERE id = 1")

            for cancion in nuevas:
                cursor.execute(
                    """INSERT INTO recomendaciones_guardadas (clave, cancion)
                       VALUES (%s, %s::jsonb) ON CONFLICT (clave) DO NOTHING""",
                    (_clave_guardada_recomendacion(cancion), json.dumps(cancion, ensure_ascii=False))
                )
    return _leer_guardadas_recomendaciones_bd()


def _quitar_guardada_recomendaciones_bd(clave):
    import psycopg
    with psycopg.connect(_url_bd_recomendaciones(), connect_timeout=10) as conexion:
        with conexion.cursor() as cursor:
            _preparar_tablas_recomendaciones(cursor)
            cursor.execute("DELETE FROM recomendaciones_guardadas WHERE clave = %s", (clave,))
            cursor.execute("UPDATE recomendaciones_guardadas_estado SET inicializado = TRUE WHERE id = 1")
    return _leer_guardadas_recomendaciones_bd()


def _leer_guardadas_recomendaciones():
    if _url_bd_recomendaciones():
        return _leer_guardadas_recomendaciones_bd()
    try:
        datos = json.loads(_RUTA_GUARDADAS_RECOMENDACIONES.read_text(encoding="utf-8"))
        if not isinstance(datos, dict):
            return {"inicializado": False, "canciones": []}
        canciones = datos.get("canciones")
        if not isinstance(canciones, list):
            canciones = []
        return {"inicializado": bool(datos.get("inicializado")), "canciones": [
            c for c in canciones if isinstance(c, dict) and c.get("titulo") and c.get("artista")
        ]}
    except (OSError, json.JSONDecodeError):
        return {"inicializado": False, "canciones": []}


def _guardar_estado_recomendaciones(estado):
    temporal = _RUTA_GUARDADAS_RECOMENDACIONES.with_suffix(".tmp")
    temporal.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
    temporal.replace(_RUTA_GUARDADAS_RECOMENDACIONES)


@app.get("/api/recomendaciones/guardadas")
def api_leer_guardadas_recomendaciones():
    with _CANDADO_GUARDADAS_RECOMENDACIONES:
        estado = _leer_guardadas_recomendaciones()
    return jsonify(estado)


@app.get("/api/guardadas-diagnostico")
def api_diagnostico_guardadas():
    """Dice dónde se guardan las canciones guardadas (sin mostrar ninguna clave ni dirección)."""
    info = {"bd_configurada": bool(_url_bd_recomendaciones())}
    try:
        with _CANDADO_GUARDADAS_RECOMENDACIONES:
            estado = _leer_guardadas_recomendaciones()
        info["total_guardadas"] = len(estado.get("canciones", []))
        info["almacenamiento"] = (
            "base de datos (se conserva y se comparte entre móvil y ordenador)"
            if info["bd_configurada"] else
            "archivo en el disco del servidor (en Render gratuito se BORRA al reiniciar o redesplegar)"
        )
        info["estado"] = "correcto"
    except Exception as error:
        info["estado"] = "error"
        info["error"] = type(error).__name__ + ": " + str(error)[:200].replace(_url_bd_recomendaciones() or "\u0000", "***")
        info["almacenamiento"] = "base de datos (no responde)" if info["bd_configurada"] else "archivo del servidor (no se puede leer)"
    return jsonify(info)


@app.post("/api/recomendaciones/guardadas")
def api_anadir_guardadas_recomendaciones():
    cuerpo = request.get_json(silent=True) or {}
    canciones = cuerpo.get("canciones")
    if not isinstance(canciones, list) or len(canciones) > 1000:
        return jsonify({"error": "La lista de canciones no es válida."}), 400
    nuevas = []
    for cancion in canciones:
        if not isinstance(cancion, dict):
            continue
        titulo = str(cancion.get("titulo") or "").strip()[:300]
        artista = str(cancion.get("artista") or "").strip()[:300]
        if not titulo or not artista:
            continue
        nuevas.append({
            "titulo": titulo,
            "artista": artista,
            "anio": str(cancion.get("anio") or "")[:20],
            "genero": str(cancion.get("genero") or "")[:120],
            "relacionado_con": str(cancion.get("relacionado_con") or "")[:300],
            "album": str(cancion.get("album") or "")[:300],
            "portada": str(cancion.get("portada") or "")[:2000],
            "preview": str(cancion.get("preview") or "")[:2000],
        })
    try:
        _registrar_gustos(nuevas)
    except Exception:
        pass
    try:
        _marcar_como_tengo_lote(nuevas)  # guardar una canción = ya la tengo (también si luego la quitas de Guardadas)
    except Exception:
        pass
    with _CANDADO_GUARDADAS_RECOMENDACIONES:
        try:
            if _url_bd_recomendaciones():
                estado = _anadir_guardadas_recomendaciones_bd(nuevas)
            else:
                estado = _leer_guardadas_recomendaciones()
                existentes = {_clave_guardada_recomendacion(c): c for c in estado["canciones"]}
                for cancion in nuevas:
                    clave = _clave_guardada_recomendacion(cancion)
                    if clave not in existentes:
                        estado["canciones"].insert(0, cancion)
                        existentes[clave] = cancion
                estado["inicializado"] = True
                _guardar_estado_recomendaciones(estado)
        except Exception:
            app.logger.exception("No se pudieron guardar las recomendaciones.")
            return jsonify({"error": "No se han podido guardar las canciones. Comprueba la conexión de almacenamiento."}), 500
    return jsonify(estado)


@app.delete("/api/recomendaciones/guardadas")
def api_quitar_guardada_recomendacion():
    cuerpo = request.get_json(silent=True) or {}
    titulo = str(cuerpo.get("titulo") or "").strip()
    artista = str(cuerpo.get("artista") or "").strip()
    if not titulo or not artista:
        return jsonify({"error": "Faltan el título y el artista."}), 400
    clave_objetivo = normalizar_texto(artista) + "|" + normalizar_texto(titulo)
    with _CANDADO_GUARDADAS_RECOMENDACIONES:
        try:
            if _url_bd_recomendaciones():
                estado = _quitar_guardada_recomendaciones_bd(clave_objetivo)
            else:
                estado = _leer_guardadas_recomendaciones()
                estado["canciones"] = [
                    c for c in estado["canciones"]
                    if _clave_guardada_recomendacion(c) != clave_objetivo
                ]
                estado["inicializado"] = True
                _guardar_estado_recomendaciones(estado)
        except Exception:
            app.logger.exception("No se pudo quitar la recomendación guardada.")
            return jsonify({"error": "No se ha podido actualizar la lista del servidor."}), 500
    return jsonify(estado)


def _orden_ponderado(elementos, pesos, semilla):
    """Ordena al azar pero favoreciendo a los de más peso (misma semilla = mismo orden)."""
    generador = random.Random(semilla)
    clave_azar = [generador.random() ** (1.0 / max(0.01, float(peso))) for peso in pesos]
    indices = sorted(range(len(elementos)), key=lambda i: -clave_azar[i])
    return [elementos[i] for i in indices]


@app.post("/api/mi-musica/ya-la-tengo")
def api_ya_la_tengo():
    cuerpo = request.get_json(silent=True) or {}
    if not str(cuerpo.get("titulo") or "").strip() or not str(cuerpo.get("artista") or "").strip():
        return jsonify({"error": "Faltan el título y el artista."}), 400
    try:
        nuevas, artistas_nuevos = _marcar_como_tengo_lote([cuerpo])
    except Exception:
        return jsonify({"error": "No se ha podido guardar ahora mismo."}), 500
    return jsonify({"ok": True, "ya_estaba": nuevas == 0, "artista_nuevo": bool(artistas_nuevos)})


@app.get("/api/recomendaciones/votos")
def api_votos_recomendaciones():
    votos = _votos_recomendaciones()
    return jsonify({"votos": [
        {"artista": v.get("artista"), "titulo": v.get("titulo"), "voto": v.get("v")} for v in votos.values()
    ]})


@app.post("/api/recomendaciones/votos")
def api_votar_recomendacion():
    cuerpo = request.get_json(silent=True) or {}
    titulo = str(cuerpo.get("titulo") or "").strip()[:200]
    artista = str(cuerpo.get("artista") or "").strip()[:200]
    voto = cuerpo.get("voto")
    if not titulo or not artista or voto not in (1, -1, 0):
        return jsonify({"error": "Datos no válidos."}), 400
    clave_voto = "voto:" + _llave_voto(artista, titulo)
    try:
        if voto == 0:
            _ajuste_escribir(clave_voto, None)
        else:
            _ajuste_escribir(clave_voto, {"v": voto, "artista": artista, "titulo": titulo})
    except Exception:
        return jsonify({"error": "No se ha podido guardar tu voto."}), 500
    return jsonify({"ok": True})


def _historial_recomendadas():
    historial = _ajuste_leer("recomendadas_historial", {})
    return dict(historial) if isinstance(historial, dict) else {}


def _registrar_recomendadas(canciones, azar):
    """Apunta las canciones mostradas para no repetirlas enseguida."""
    if not canciones:
        return
    with _CANDADO_GUSTOS:
        historial = _historial_recomendadas()
        ahora = time.time()
        for c in canciones:
            llave = _llave_voto(c.get("artista"), c.get("titulo"))
            previo = historial.get(llave) if isinstance(historial.get(llave), dict) else {}
            if previo.get("azar") == azar:
                continue  # misma búsqueda (otra página): no cuenta dos veces
            historial[llave] = {"t": ahora, "n": int(previo.get("n") or 0) + 1, "azar": azar}
        historial = {k: v for k, v in historial.items()
                     if isinstance(v, dict) and ahora - float(v.get("t") or 0) < 120 * 86400}
        if len(historial) > 2500:
            historial = dict(sorted(historial.items(), key=lambda kv: kv[1]["t"])[-2500:])
        _ajuste_escribir("recomendadas_historial", historial)


_CANDADO_VISTAS_YOUTUBE = threading.Lock()
_DIAS_VISTAS_YOUTUBE = 30


def _vistas_youtube_guardadas():
    """{llave artista|título: [visualizaciones, momento]} de consultas anteriores (duran 30 días)."""
    datos = _ajuste_leer("popularidad_youtube", {})
    return dict(datos) if isinstance(datos, dict) else {}


def _consultar_vistas_youtube(artista, titulo, timeout=4):
    """Visualizaciones del vídeo más visto de esa canción en YouTube (0 si no aparece)."""
    titulo_nucleo = _clave_titulo_coleccion(titulo) or normalizar_texto(titulo)
    artista_n = normalizar_texto(artista)
    primer_artista = normalizar_texto(re.split(r",|&| feat\.? | ft\.? | x | y ", str(artista or ""), maxsplit=1)[0])
    mejor = 0
    for video in _youtube_resultados(str(artista) + " " + str(titulo), timeout=timeout):
        texto_v = normalizar_texto(video.get("titulo")) + " " + normalizar_texto(video.get("canal"))
        if titulo_nucleo and titulo_nucleo not in normalizar_texto(video.get("titulo")):
            continue
        if not ((artista_n and artista_n in texto_v) or (primer_artista and primer_artista in texto_v)):
            continue
        if re.search(r"\b(karaoke|cover|reaction|tutorial)\b", str(video.get("titulo") or ""), re.IGNORECASE):
            continue
        mejor = max(mejor, int(video.get("vistas") or 0))
    return mejor


def _completar_vistas_youtube(pistas, consultar_nuevas=True, max_consultas=24, limite_segundos=6.0):
    """Pone «vistas_youtube» en cada pista: primero lo ya guardado; si se permite, consulta las que falten
    (en paralelo y con tiempo máximo, para no agotar la petición en Render)."""
    from concurrent.futures import ThreadPoolExecutor, wait
    guardadas = _vistas_youtube_guardadas()
    ahora = time.time()
    faltan = []
    for pista in pistas:
        llave = _llave_voto(pista.get("artista"), pista.get("titulo"))
        dato = guardadas.get(llave)
        if isinstance(dato, list) and len(dato) == 2 and ahora - float(dato[1] or 0) < _DIAS_VISTAS_YOUTUBE * 86400:
            pista["vistas_youtube"] = int(dato[0] or 0)
        elif len(faltan) < max_consultas:
            faltan.append((llave, pista))
    if not consultar_nuevas or not faltan:
        return
    ejecutor = ThreadPoolExecutor(max_workers=8)
    futuros = {ejecutor.submit(_consultar_vistas_youtube, p.get("artista"), p.get("titulo")): (llave, p)
               for llave, p in faltan}
    hechos, _ = wait(futuros, timeout=limite_segundos)
    ejecutor.shutdown(wait=False, cancel_futures=True)
    nuevas = {}
    for futuro in hechos:
        llave, pista = futuros[futuro]
        try:
            vistas = int(futuro.result() or 0)
        except Exception:
            continue  # YouTube no respondió: se intentará otro día
        pista["vistas_youtube"] = vistas
        nuevas[llave] = [vistas, int(ahora)]
    if nuevas:
        try:
            with _CANDADO_VISTAS_YOUTUBE:
                actuales = _vistas_youtube_guardadas()
                actuales.update(nuevas)
                actuales = {k: v for k, v in actuales.items()
                            if isinstance(v, list) and len(v) == 2 and ahora - float(v[1] or 0) < _DIAS_VISTAS_YOUTUBE * 86400}
                if len(actuales) > 3000:
                    actuales = dict(sorted(actuales.items(), key=lambda kv: kv[1][1])[-3000:])
                _ajuste_escribir("popularidad_youtube", actuales)
        except Exception as error:
            app.logger.info("Recomendaciones: no se pudieron guardar las visitas de YouTube: %s", error)


def _escala_log(valor, minimo, maximo):
    """0 si valor <= minimo, 1 si >= maximo, y en medio en escala logarítmica."""
    if not valor or valor <= minimo:
        return 0.0
    return min(1.0, math.log10(valor / minimo) / math.log10(maximo / minimo))


def _popularidad_combinada(pista):
    """Lo conocida que es una canción (0 a 1) mezclando Deezer, Last.fm y YouTube.
    Si falta alguna fuente, se reparte su peso entre las demás."""
    partes = []
    rank_deezer = int(pista.get("popularidad") or 0)
    if rank_deezer > 0:
        partes.append((0.30, min(1.0, rank_deezer / 1000000) ** 0.5))
    oyentes_lastfm = int(pista.get("reproducciones_lastfm") or 0)
    if oyentes_lastfm > 0:
        partes.append((0.25, _escala_log(oyentes_lastfm, 10000, 30000000)))
    vistas_yt = int(pista.get("vistas_youtube") or 0)
    if vistas_yt > 0:  # 0 = no se encontró el vídeo: no se castiga, se usa el resto
        partes.append((0.45, _escala_log(vistas_yt, 100000, 1000000000)))
    if not partes:
        return 0.0
    return sum(peso * valor for peso, valor in partes) / sum(peso for peso, _ in partes)


def _diversificar_recomendaciones(lista, tam_pagina=10, max_por_semilla=3):
    """Cada tanda de 10 sin repetir artista y sin que casi todas salgan «similar a» lo mismo."""
    restantes = list(lista)
    resultado = []
    while restantes:
        pagina, resto = [], []
        artistas_pagina, semillas_pagina = set(), {}
        for p in restantes:
            artista_p = normalizar_texto(p.get("artista"))
            semilla_p = str(p.get("relacionado_con") or "")
            if len(pagina) < tam_pagina and artista_p not in artistas_pagina and semillas_pagina.get(semilla_p, 0) < max_por_semilla:
                pagina.append(p)
                artistas_pagina.add(artista_p)
                semillas_pagina[semilla_p] = semillas_pagina.get(semilla_p, 0) + 1
            else:
                resto.append(p)
        if len(pagina) < tam_pagina and resto:
            faltan = tam_pagina - len(pagina)
            pagina += resto[:faltan]
            resto = resto[faltan:]
        resultado += pagina
        restantes = resto
    return resultado


@app.get("/api/recomendaciones")
def api_recomendaciones():
    """Recomienda temas ajenos a la biblioteca usando una muestra aleatoria de toda la colección."""
    inicio_peticion = time.time()
    genero_solicitado = (request.args.get("genero") or "").strip()
    decada_solicitada = (request.args.get("decada") or "").strip()
    if decada_solicitada and not re.fullmatch(r"(19|20)\d0", decada_solicitada):
        decada_solicitada = ""
    try:
        semilla_azar = int(request.args.get("azar") or 0)
    except (TypeError, ValueError):
        semilla_azar = 0
    # La misma semilla mantiene las recomendaciones estables al paginar;
    # al pulsar «Buscar recomendaciones», el navegador genera otra semilla.
    try:
        inicio = max(0, min(int(request.args.get("inicio") or 0), 500))
    except (TypeError, ValueError):
        inicio = 0

    ruta_biblioteca = BASE / "mi_musica.json"
    try:
        biblioteca = _biblioteca_completa()
    except (OSError, json.JSONDecodeError):
        return jsonify({"error": "No se ha podido leer tu biblioteca musical."}), 503
    if not isinstance(biblioteca, list) or not biblioteca:
        return jsonify({"error": "Tu biblioteca está vacía o no está disponible todavía."}), 503

    def clave(valor):
        return normalizar_texto(valor)

    existentes = set()
    artistas = {}
    generos_por_artista = {}
    for pista in biblioteca:
        if not isinstance(pista, dict):
            continue
        artista = str(pista.get("artista") or "").strip()
        titulo = str(pista.get("titulo") or "").strip()
        genero = str(pista.get("genero") or "").strip()
        if artista and titulo:
            existentes.add((clave(artista), clave(titulo)))
        if artista:
            entrada = artistas.setdefault(clave(artista), {"nombre": artista, "total": 0, "generos": {}})
            entrada["total"] += 1
            if genero:
                entrada["generos"][genero] = entrada["generos"].get(genero, 0) + 1
                generos_por_artista.setdefault(clave(artista), {})
                generos_por_artista[clave(artista)][genero] = generos_por_artista[clave(artista)].get(genero, 0) + 1

    generos = sorted({g for p in biblioteca if isinstance(p, dict) for g in [str(p.get("genero") or "").strip()] if g}, key=str.casefold)
    semillas = sorted(artistas.values(), key=lambda a: (-a["total"], a["nombre"].casefold()))
    if genero_solicitado:
        semillas = [a for a in semillas if a["generos"] and max(a["generos"], key=a["generos"].get).casefold() == genero_solicitado.casefold()]
    semillas = semillas[:5]
    if not semillas:
        return jsonify({"canciones": [], "generos": generos, "total_biblioteca": len(biblioteca),
                        "error": "No hay suficientes artistas en tu colección para ese género."}), 200

    candidatos = {}
    cache_peticion = {}

    def consultar(url, timeout=4):
        # Todas las recomendaciones deben quedar acotadas: Gunicorn mata el
        # trabajador si una cadena de catálogos externos tarda demasiado.
        timeout = min(timeout, 1.0 if decada_solicitada else 1.5)
        if url in cache_peticion:
            return cache_peticion[url]
        guardado_global = _CACHE_EXTERNA.get(url)
        if guardado_global and time.time() - guardado_global[0] < _CACHE_EXTERNA_SEGUNDOS:
            cache_peticion[url] = guardado_global[1]
            return guardado_global[1]
        try:
            pet = Request(url, headers={"User-Agent": "MiRadarMusical/1.0"})
            with urlopen(pet, timeout=timeout) as respuesta:
                datos = json.loads(respuesta.read().decode("utf-8"))
            if isinstance(datos, dict) and not datos.get("error"):
                cache_peticion[url] = datos
                if len(_CACHE_EXTERNA) > 4000:
                    _CACHE_EXTERNA.clear()
                _CACHE_EXTERNA[url] = (time.time(), datos)
                return datos
        except Exception as error:
            app.logger.info("Recomendaciones: fallo consultando catálogo: %s", error)
        cache_peticion[url] = {}
        return {}

    def añadir_candidata(pista, semilla, peso, fuente, completar_datos=True, reproducciones_lfm=0):
        # Lo que nace de una canción guardada pesa mucho más; de un «me gusta», algo más.
        peso = peso * {"guardada": 1.6, "megusta": 1.25}.get(semilla.get("origen"), 1.0)
        titulo = str(pista.get("title") or pista.get("titulo") or pista.get("name") or "").strip()
        artista_info = pista.get("artist") or {}
        nombre_artista = str(artista_info.get("name") or pista.get("artista") or "").strip()
        if not titulo or not nombre_artista:
            return
        llave = (clave(nombre_artista), clave(titulo))
        if llave in existentes:
            return
        # Si la recomendación viene de Last.fm sin ID de Deezer, buscar una ficha
        # fiable por artista y título para recuperar portada, álbum y fecha.
        album_inicial = pista.get("album") or {}
        fecha_inicial = (pista.get("release_date") or album_inicial.get("release_date") or
                         pista.get("releaseDate") or pista.get("date") or "")
        portada_inicial = (album_inicial.get("cover_xl") or album_inicial.get("cover_big") or
                           album_inicial.get("cover_medium") or album_inicial.get("cover") or
                           pista.get("cover_xl") or pista.get("cover_big") or "")
        if completar_datos and (not pista.get("id") or not fecha_inicial or not portada_inicial):
            consulta_dz = urlencode({"q": 'artist:"' + nombre_artista + '" track:"' + titulo + '"', "limit": 10})
            resultados_dz = consultar("https://api.deezer.com/search/track?" + consulta_dz).get("data") or []
            objetivo_artista, objetivo_titulo = clave(nombre_artista), clave(titulo)
            posibles = []
            for resultado_dz in resultados_dz:
                artista_dz = clave((resultado_dz.get("artist") or {}).get("name") or "")
                titulo_dz = clave(resultado_dz.get("title") or "")
                similitud_dz = difflib.SequenceMatcher(None, objetivo_titulo, titulo_dz).ratio()
                if artista_dz == objetivo_artista and (titulo_dz == objetivo_titulo or similitud_dz >= 0.72):
                    posibles.append((int(titulo_dz == objetivo_titulo), similitud_dz, resultado_dz))
            if posibles:
                mejor_dz = max(posibles, key=lambda x: (x[0], x[1]))[2]
                pista = {**mejor_dz, **pista} if pista.get("id") else mejor_dz
        # Completar los datos con Deezer: la búsqueda resumida no siempre incluye
        # fecha ni una portada de tamaño utilizable.
        album = pista.get("album") or {}
        fecha_lanzamiento = (pista.get("release_date") or album.get("release_date") or
                             pista.get("releaseDate") or pista.get("date") or "")
        tiene_portada = bool(album.get("cover_xl") or album.get("cover_big") or
                             album.get("cover_medium") or album.get("cover") or
                             pista.get("cover_xl") or pista.get("cover_big"))
        if completar_datos and pista.get("id") and (not fecha_lanzamiento or not tiene_portada or not pista.get("preview")):
            detalle = consultar("https://api.deezer.com/track/" + str(pista["id"]), timeout=5)
            if detalle:
                pista = {**pista, **detalle}
                album = pista.get("album") or album
                fecha_lanzamiento = (pista.get("release_date") or album.get("release_date") or
                                     pista.get("releaseDate") or pista.get("date") or fecha_lanzamiento)
        # La fecha suele estar en la ficha del álbum, aunque falte en la canción.
        if completar_datos and album.get("id") and (not fecha_lanzamiento or not (album.get("cover_xl") or album.get("cover_big") or album.get("cover_medium") or album.get("cover"))):
            detalle_album = consultar("https://api.deezer.com/album/" + str(album["id"]), timeout=5)
            if detalle_album:
                album = {**album, **detalle_album}
                pista["album"] = album
                fecha_lanzamiento = (pista.get("release_date") or album.get("release_date") or
                                     pista.get("releaseDate") or pista.get("date") or fecha_lanzamiento)
        portada = (album.get("cover_xl") or album.get("cover_big") or album.get("cover_medium") or
                   album.get("cover") or pista.get("cover_xl") or pista.get("cover_big") or "")
        if not portada:
            imagenes = pista.get("image") or []
            if isinstance(imagenes, list):
                portada = next((im.get("#text") or im.get("url") for im in reversed(imagenes)
                                if isinstance(im, dict) and (im.get("#text") or im.get("url"))), "")
        # Normalizar URLs antiguas/protocol-relative antes de enviarlas al navegador.
        if isinstance(portada, str):
            portada = portada.strip()
            if portada.startswith("//"):
                portada = "https:" + portada
            elif portada.startswith("http://"):
                portada = "https://" + portada[len("http://"):]
            if not portada.startswith("https://"):
                portada = ""
        else:
            portada = ""
        popularidad_deezer = max(0, int(pista.get("rank") or 0))
        # Hasta 45 puntos según lo conocida que es la canción (raíz cuadrada: 1.000.000 = 45, 100.000 = 14, 10.000 = 4,5).
        puntaje = peso * 100 + 45 * (min(1.0, popularidad_deezer / 1000000) ** 0.5)
        actual = candidatos.get(llave)
        try:
            reproducciones_lfm = max(int(reproducciones_lfm or 0), int((actual or {}).get("reproducciones_lastfm") or 0))
        except (TypeError, ValueError):
            reproducciones_lfm = 0
        if actual and actual["puntuacion"] >= puntaje:
            if reproducciones_lfm:
                actual["reproducciones_lastfm"] = reproducciones_lfm
            return
        coincidencia_anio = re.search(r"(?:19|20)\d{2}", str(fecha_lanzamiento))
        anio = coincidencia_anio.group(0) if coincidencia_anio else ""
        candidatos[llave] = {
            "titulo": titulo,
            "artista": nombre_artista,
            "album": album.get("title") or "",
            "album_id": str(album.get("id") or ""),
            "portada": portada,
            "preview": pista.get("preview") or "",
            "anio": anio,
            "url": pista.get("link") or pista.get("url") or "",
            "genero": genero_solicitado or (max(semilla["generos"], key=semilla["generos"].get) if semilla.get("generos") else ""),
            "relacionado_con": semilla["nombre"],
            "puntuacion": puntaje,
            "popularidad": popularidad_deezer,
            "reproducciones_lastfm": reproducciones_lfm,
            "fuente_recomendacion": fuente
        }

    # Primera opción: similitud entre canciones en Last.fm. Reutiliza LASTFM_API_KEY,
    # que ya emplea la aplicación para consultar información musical.
    clave_lastfm = (os.environ.get("LASTFM_API_KEY") or "").strip()
    semillas_pistas = []
    for pista in biblioteca:
        if not isinstance(pista, dict):
            continue
        artista = str(pista.get("artista") or "").strip()
        titulo = str(pista.get("titulo") or "").strip()
        genero = str(pista.get("genero") or "").strip()
        if not artista or not titulo:
            continue
        if genero_solicitado and genero.casefold() != genero_solicitado.casefold():
            continue
        anio_pista = str(pista.get("anio") or "").strip()
        if decada_solicitada and not anio_pista.startswith(decada_solicitada[:3]):
            continue
        semillas_pistas.append({
            "nombre": artista, "titulo": titulo, "genero": genero, "anio": anio_pista
        })
    # En una búsqueda por década, las semillas salen exclusivamente de canciones
    # de esa época presentes en la biblioteca. En la búsqueda general se mantiene
    # la selección aleatoria de toda la colección.
    # La semilla del navegador hace que las páginas siguientes mantengan la misma selección.
    if decada_solicitada or not semillas_pistas:
        random.Random(semilla_azar).shuffle(semillas_pistas)
    else:
        # Más probabilidad para los artistas de los que tienes más canciones (sin dejar fuera al resto).
        pesos_semilla = [max(1, artistas.get(clave(s["nombre"]), {}).get("total", 1)) ** 0.5 for s in semillas_pistas]
        semillas_pistas = _orden_ponderado(semillas_pistas, pesos_semilla, semilla_azar)
    votos_usuario = _votos_recomendaciones()
    try:
        with _CANDADO_GUARDADAS_RECOMENDACIONES:
            guardadas_usuario = [g for g in _leer_guardadas_recomendaciones().get("canciones", []) if isinstance(g, dict)]
    except Exception:
        guardadas_usuario = []
    try:
        # El historial recuerda todo lo que has guardado alguna vez, aunque luego lo borres.
        historial_gustos = _ajuste_leer("historial_gustos", [])
        historial_gustos = [g for g in historial_gustos if isinstance(g, dict)] if isinstance(historial_gustos, list) else []
        llaves_actuales = {_llave_voto(g.get("artista"), g.get("titulo")) for g in guardadas_usuario}
        llaves_historial = {_llave_voto(g.get("artista"), g.get("titulo")) for g in historial_gustos}
        pendientes_historial = [g for g in guardadas_usuario if _llave_voto(g.get("artista"), g.get("titulo")) not in llaves_historial]
        if pendientes_historial:
            _registrar_gustos(pendientes_historial)
        guardadas_usuario = guardadas_usuario + [
            g for g in historial_gustos if _llave_voto(g.get("artista"), g.get("titulo")) not in llaves_actuales
        ]
    except Exception:
        pass
    hay_gustadas_semilla = False
    if not decada_solicitada and not genero_solicitado:
        # Guardar una canción significa que te gusta: las guardadas y los «me gusta»
        # pasan a ser puntos de partida (hasta 3 por búsqueda).
        # Las guardadas pesan mucho (las más recientes, más aún); los «me gusta», algo.
        gustadas, pesos_gustadas = {}, {}
        for posicion_g, g in enumerate(guardadas_usuario):
            if g.get("artista") and g.get("titulo"):
                llave_g = _llave_voto(g["artista"], g["titulo"])
                if llave_g not in gustadas:
                    gustadas[llave_g] = {"nombre": str(g["artista"]), "titulo": str(g["titulo"]),
                                         "genero": "", "anio": "", "origen": "guardada"}
                    pesos_gustadas[llave_g] = 6.0 if posicion_g < 25 else 4.0
        for v in votos_usuario.values():
            if v.get("v") == 1 and v.get("artista") and v.get("titulo"):
                llave_g = _llave_voto(v["artista"], v["titulo"])
                if llave_g not in gustadas:
                    gustadas[llave_g] = {"nombre": str(v["artista"]), "titulo": str(v["titulo"]),
                                         "genero": "", "anio": "", "origen": "megusta"}
                    pesos_gustadas[llave_g] = 2.0
        if gustadas:
            llaves_g = list(gustadas)
            elegidas_g = _orden_ponderado(llaves_g, [pesos_gustadas[k] for k in llaves_g], semilla_azar)[:3]
            semillas_pistas = [gustadas[k] for k in elegidas_g] + semillas_pistas
            hay_gustadas_semilla = True
    semillas_lastfm = []
    artistas_semilla = set()
    # Ampliar las referencias por década para que la personalización no dependa
    # de solo dos canciones. El conjunto de semillas sigue siendo diverso por artista.
    # Con canciones guardadas/«me gusta» hay una referencia más, para no quitar sitio a tu biblioteca.
    limite_semillas = 5 if decada_solicitada else (4 if hay_gustadas_semilla else 3)
    for pista_semilla in semillas_pistas:
        artista_clave = clave(pista_semilla["nombre"])
        if artista_clave in artistas_semilla:
            continue
        semillas_lastfm.append(pista_semilla)
        artistas_semilla.add(artista_clave)
        if len(semillas_lastfm) >= limite_semillas:
            break

    if clave_lastfm and semillas_lastfm and not decada_solicitada:
        try:
            urls_lastfm = [
                "https://ws.audioscrobbler.com/2.0/?" + urlencode({
                    "method": "track.getSimilar", "artist": s_["nombre"], "track": s_["titulo"],
                    "api_key": clave_lastfm, "format": "json", "autocorrect": 1, "limit": 12})
                for s_ in semillas_lastfm
            ]
            with EJECUTOR_HILOS(max_workers=3) as ejecutor_pf:
                list(ejecutor_pf.map(lambda u_: consultar(u_, timeout=6), urls_lastfm))
            urls_deezer = []
            for u_ in urls_lastfm:
                similares_pf = ((cache_peticion.get(u_) or {}).get("similartracks") or {}).get("track") or []
                if isinstance(similares_pf, dict):
                    similares_pf = [similares_pf]
                for similar_pf in similares_pf[:12]:
                    titulo_pf = str(similar_pf.get("name") or "").strip()
                    artista_pf = str((similar_pf.get("artist") or {}).get("name") or "").strip()
                    if titulo_pf and artista_pf and (clave(artista_pf), clave(titulo_pf)) not in existentes:
                        urls_deezer.append("https://api.deezer.com/search/track?" + urlencode({
                            "q": 'artist:"' + artista_pf + '" track:"' + titulo_pf + '"', "limit": 8}))
            with EJECUTOR_HILOS(max_workers=8) as ejecutor_pf:
                list(ejecutor_pf.map(consultar, urls_deezer))
        except Exception as error_pf:
            app.logger.info("Recomendaciones: precarga en paralelo no disponible: %s", error_pf)
    if clave_lastfm:
        for indice, semilla in enumerate(semillas_lastfm):
            params = urlencode({
                "method": "track.getSimilar",
                "artist": semilla["nombre"],
                "track": semilla["titulo"],
                "api_key": clave_lastfm,
                "format": "json",
                "autocorrect": 1,
                "limit": 12
            })
            datos = consultar("https://ws.audioscrobbler.com/2.0/?" + params, timeout=6)
            similares = (datos.get("similartracks") or {}).get("track") or []
            if isinstance(similares, dict):
                similares = [similares]
            for similar in similares[:12]:
                titulo = str(similar.get("name") or "").strip()
                artista_info = similar.get("artist") or {}
                nombre_artista = str(artista_info.get("name") or "").strip()
                if not titulo or not nombre_artista or (clave(nombre_artista), clave(titulo)) in existentes:
                    continue
                # Last.fm descubre el tema; Deezer aporta portada, álbum, enlace y muestra.
                # En búsquedas por década, guardar el descubrimiento de Last.fm sin
                # consultas Deezer individuales; reservar tiempo para comprobar los años.
                if decada_solicitada:
                    añadir_candidata({
                        "titulo": titulo, "artist": {"name": nombre_artista},
                        "url": similar.get("url") or "", "image": similar.get("image") or []
                    }, semilla, max(0.5, float(similar.get("match") or 0.5)), "Last.fm",
                       completar_datos=False, reproducciones_lfm=similar.get("playcount"))
                    continue
                q = urlencode({"q": 'artist:"' + nombre_artista + '" track:"' + titulo + '"', "limit": 8})
                resultados_deezer = consultar("https://api.deezer.com/search/track?" + q).get("data") or []
                objetivo_artista, objetivo_titulo = clave(nombre_artista), clave(titulo)
                mejor = None
                mejor_puntuacion = 0.0
                for resultado in resultados_deezer:
                    artista_dz = str((resultado.get("artist") or {}).get("name") or "")
                    titulo_dz = str(resultado.get("title") or "")
                    puntuacion = difflib.SequenceMatcher(None, objetivo_artista, clave(artista_dz)).ratio() * 0.45
                    puntuacion += difflib.SequenceMatcher(None, objetivo_titulo, clave(titulo_dz)).ratio() * 0.55
                    if objetivo_artista == clave(artista_dz):
                        puntuacion += 0.25
                    if objetivo_titulo == clave(titulo_dz):
                        puntuacion += 0.30
                    if puntuacion > mejor_puntuacion:
                        mejor, mejor_puntuacion = resultado, puntuacion
                # La coincidencia exacta de título era demasiado estricta: versiones,
                # signos o subtítulos podían dejar fuera resultados válidos de Deezer.
                # Exigir el mismo artista y una similitud razonable del título evita
                # asignar portadas de otro artista sin perder variantes legítimas.
                similitud_titulo = (difflib.SequenceMatcher(
                    None, objetivo_titulo, clave((mejor or {}).get("title") or "")
                ).ratio() if mejor else 0.0)
                if (mejor and objetivo_artista == clave((mejor.get("artist") or {}).get("name"))
                        and (objetivo_titulo == clave(mejor.get("title")) or similitud_titulo >= 0.72)):
                    # La búsqueda de Deezer ya aporta portada, álbum y muestra.
                    # Evitar una consulta extra por canción: Render estaba agotando
                    # el tiempo de la petición al encadenar llamadas externas.
                    añadir_candidata(mejor, semilla, max(0.5, float(similar.get("match") or 0.5)) * 1.2,
                                     "Last.fm", completar_datos=False,
                                     reproducciones_lfm=similar.get("playcount"))
                else:
                    # Si Deezer no encuentra una coincidencia fiable, conservar los
                    # datos originales de Last.fm, sin atribuirle la portada de otro tema.
                    añadir_candidata({
                        "titulo": titulo, "artist": {"name": nombre_artista},
                        "url": similar.get("url") or "",
                        "image": similar.get("image") or []
                    }, semilla, max(0.5, float(similar.get("match") or 0.5)), "Last.fm",
                       completar_datos=False, reproducciones_lfm=similar.get("playcount"))

    fuente_final = "Last.fm + Deezer + tu biblioteca" if candidatos else "Deezer + tu biblioteca"

    # Si Last.fm no está configurado o no devuelve suficientes temas, completar con el
    # sistema anterior de artistas relacionados de Deezer.
    # Fuente nueva: artistas parecidos a todo tu gusto (lo guardado pesa más) y lo más popular
    # que aún no tienes de tus artistas. Se limita en tiempo para no agotar la petición.
    def recomendar_por_artistas_parecidos():
        inicio_fuente = time.time()
        pesos_artista = {}
        for k, datos_a in artistas.items():
            pesos_artista[k] = [datos_a["nombre"], max(1, datos_a["total"]) ** 0.5]
        for g in guardadas_usuario:
            nombre_g = str(g.get("artista") or "").strip()
            if nombre_g:
                entrada_g = pesos_artista.setdefault(clave(nombre_g), [nombre_g, 1.0])
                entrada_g[1] += 6.0  # guardar = mucho peso
        for v in votos_usuario.values():
            nombre_v = str(v.get("artista") or "").strip()
            if nombre_v and v.get("v") == 1:
                entrada_v = pesos_artista.setdefault(clave(nombre_v), [nombre_v, 1.0])
                entrada_v[1] += 2.0  # «me gusta» = algo de peso
        if not pesos_artista:
            return
        claves = list(pesos_artista)
        elegidos = _orden_ponderado(claves, [pesos_artista[k][1] for k in claves], semilla_azar ^ 0x2F1B)[:8]

        def id_de_artista(k):
            nombre_k = pesos_artista[k][0]
            fijado = _ajuste_leer("artista_deezer:" + clave(nombre_k), "")
            if str(fijado or "").isdigit():
                return str(fijado)
            datos_k = consultar("https://api.deezer.com/search/artist?" + urlencode({"q": nombre_k, "limit": 8})).get("data") or []
            iguales_k = [a for a in datos_k if clave(a.get("name")) == k]
            if not iguales_k:
                return ""
            return str(max(iguales_k, key=lambda a: int(a.get("nb_fan") or 0)).get("id") or "")

        def trabajo(k):
            try:
                id_k = id_de_artista(k)
                if not id_k:
                    return k, "", []
                relacionados_k = consultar("https://api.deezer.com/artist/" + id_k + "/related?" + urlencode({"limit": 12})).get("data") or []
                return k, id_k, relacionados_k
            except Exception:
                return k, "", []

        with EJECUTOR_HILOS(max_workers=4) as ejecutor:
            resultados_k = list(ejecutor.map(trabajo, elegidos))
        if time.time() - inicio_fuente > 6:
            return

        puntos = {}
        for k, id_k, relacionados_k in resultados_k:
            for posicion, rel in enumerate(relacionados_k):
                id_rel = str(rel.get("id") or "")
                if not id_rel or clave(rel.get("name")) in artistas:
                    continue  # solo artistas nuevos para ti
                entrada_rel = puntos.setdefault(id_rel, {"nombre": rel.get("name") or "", "fans": int(rel.get("nb_fan") or 0), "puntos": 0.0, "quien": []})
                entrada_rel["puntos"] += pesos_artista[k][1] * max(0.2, 1.0 - posicion * 0.06)
                if pesos_artista[k][0] not in entrada_rel["quien"]:
                    entrada_rel["quien"].append(pesos_artista[k][0])
        mejores = sorted(puntos.items(), key=lambda kv: (-kv[1]["puntos"], -kv[1]["fans"]))[:10]
        maximo = mejores[0][1]["puntos"] if mejores else 1.0

        def top_de(par):
            id_rel, datos_rel = par
            top_rel = consultar("https://api.deezer.com/artist/" + id_rel + "/top?" + urlencode({"limit": 20})).get("data") or []
            return datos_rel, top_rel

        def top_propio(par):
            k, id_k = par
            return k, consultar("https://api.deezer.com/artist/" + id_k + "/top?" + urlencode({"limit": 25})).get("data") or []

        propios = [(k, id_k) for k, id_k, _ in resultados_k if id_k][:3]
        with EJECUTOR_HILOS(max_workers=4) as ejecutor:
            tops_nuevos = list(ejecutor.map(top_de, mejores))
            tops_propios = list(ejecutor.map(top_propio, propios))
        for datos_rel, top_rel in tops_nuevos:
            semilla_rel = {"nombre": " + ".join(datos_rel["quien"][:3]), "generos": {}}
            peso_rel = 0.55 + 0.45 * (datos_rel["puntos"] / maximo)
            for pista in top_rel:
                añadir_candidata(pista, semilla_rel, peso_rel, "Artistas parecidos", completar_datos=False)
        for k, top_k in tops_propios:
            semilla_k = {"nombre": pesos_artista[k][0], "generos": artistas.get(k, {}).get("generos", {})}
            for pista in top_k:
                añadir_candidata(pista, semilla_k, 0.9, "Tus artistas", completar_datos=False)

    if not decada_solicitada and not genero_solicitado:
        try:
            recomendar_por_artistas_parecidos()
        except Exception as error:
            app.logger.info("Recomendaciones: fuente de artistas parecidos no disponible: %s", error)

    if len(candidatos) < 10 or decada_solicitada:
        semillas_artistas = list(artistas.values())
        if genero_solicitado:
            semillas_artistas = [a for a in semillas_artistas if a["generos"] and
                                 max(a["generos"], key=a["generos"].get).casefold() == genero_solicitado.casefold()]
        if decada_solicitada:
            artistas_con_canciones_de_decada = {
                clave(str(p.get("artista") or ""))
                for p in biblioteca
                if isinstance(p, dict)
                and str(p.get("artista") or "").strip()
                and str(p.get("anio") or "").strip().startswith(decada_solicitada[:3])
                and (not genero_solicitado or
                     str(p.get("genero") or "").strip().casefold() == genero_solicitado.casefold())
            }
            semillas_artistas = [
                a for a in semillas_artistas
                if clave(a["nombre"]) in artistas_con_canciones_de_decada
            ]
        # En búsquedas por década, las referencias de Deezer también deben proceder
        # de artistas que tengas en la biblioteca durante esa época. La búsqueda
        # general conserva su selección previa.
        random.Random(semilla_azar ^ 0x5F3759DF).shuffle(semillas_artistas)
        semillas_artistas = semillas_artistas[:4 if decada_solicitada else 3]
        for semilla in semillas_artistas:
            q = urlencode({"q": semilla["nombre"], "limit": 8})
            datos_artista = consultar("https://api.deezer.com/search/artist?" + q)
            objetivo = clave(semilla["nombre"])
            artistas_deezer = datos_artista.get("data") or []
            if not artistas_deezer:
                continue
            coincidencia = next((a for a in artistas_deezer if clave(a.get("name")) == objetivo), None)
            if not coincidencia:
                coincidencia = max(artistas_deezer, key=lambda a: difflib.SequenceMatcher(None, objetivo, clave(a.get("name"))).ratio())
                if difflib.SequenceMatcher(None, objetivo, clave(coincidencia.get("name"))).ratio() < 0.82:
                    continue
            # Al filtrar por década hace falta una muestra más amplia: el top 8
            # habitual suele dejar fuera canciones antiguas o con fecha disponible.
            limite_relacionados = 3 if decada_solicitada else 2
            relacionados = consultar("https://api.deezer.com/artist/" + str(coincidencia.get("id")) +
                                     "/related?" + urlencode({"limit": limite_relacionados})).get("data") or []
            objetivos = [(a, 1.0) for a in relacionados[:limite_relacionados]] or [(coincidencia, 0.55)]
            for artista_rel, peso in objetivos:
                id_rel = artista_rel.get("id")
                if not id_rel:
                    continue
                limite_top = 40 if decada_solicitada else 6
                top = consultar("https://api.deezer.com/artist/" + str(id_rel) +
                                "/top?" + urlencode({"limit": limite_top})).get("data") or []
                for pista in top:
                    # Las pistas del top de Deezer ya incluyen datos básicos; no
                    # hacer búsquedas de detalle/álbum por cada resultado.
                    añadir_candidata(pista, semilla, peso, "Deezer", completar_datos=False)

    # No rellenar las búsquedas por década con canciones genéricas de MusicBrainz:
    # las recomendaciones visibles deben proceder de similitudes con tu biblioteca.

    if decada_solicitada:
        # Deezer a menudo no incluye fecha. Completar los años por tandas y seguir
        # avanzando mientras no haya suficientes canciones de la década solicitada.
        # La versión anterior solo consultaba 60 candidatas: si encontraba 3 años 80,
        # descartaba el resto aunque hubiera más canciones válidas detrás.
        from concurrent.futures import ThreadPoolExecutor
        objetivo_resultados = inicio + 10
        # Mantener el orden de descubrimiento cuando la puntuación empata.
        # Ordenar por artista/título alfabéticamente sesgaba las 60 consultas de año.
        candidatos_ordenados = sorted(
            candidatos.values(),
            key=lambda p: -p.get("puntuacion", 0)
        )
        # Revisar también años fuera de la década: pueden venir de una reedición.
        pendientes_anio = [p for p in candidatos_ordenados
                           if not str(p.get("anio") or "").strip().startswith(decada_solicitada[:3])]
        anios_diagnostico = {"consultas": 0, "respuestas": 0, "coincidencias": 0, "con_anio": 0, "errores": 0}
        bloqueo_diagnostico = threading.Lock()
        app.logger.warning(
            "Recomendaciones por década: década=%s, candidatos=%s, ya_con_año=%s, pendientes_de_verificar=%s",
            decada_solicitada, len(candidatos_ordenados),
            len(candidatos_ordenados) - len(pendientes_anio), len(pendientes_anio)
        )
        # Límite conservador para evitar que Gunicorn mate al trabajador por tiempo.
        # Revisar más candidatas y repartir las consultas por toda la lista; las primeras
        # por puntuación suelen ser éxitos recientes y sesgan las décadas antiguas.
        candidatas_para_anio = list(pendientes_anio)
        random.Random(semilla_azar ^ 0x6A09E667).shuffle(candidatas_para_anio)
        max_consultas_anio = min(len(candidatas_para_anio), 120)

        def completar_anio_decada(pista):
            # Si falta el año, aprovechar primero el álbum que ya devuelve Deezer.
            # Si el álbum da un año de otra década, contrastarlo con Apple antes de descartarlo.
            anio_actual = str(pista.get("anio") or "").strip()
            album_id = str(pista.get("album_id") or "").strip()
            if album_id and not anio_actual:
                try:
                    peticion_album = Request(
                        "https://api.deezer.com/album/" + album_id,
                        headers={"User-Agent": "MiRadarMusical/1.0"}
                    )
                    with urlopen(peticion_album, timeout=2.0) as respuesta_album:
                        datos_album = json.loads(respuesta_album.read().decode("utf-8"))
                    fecha_album = str(datos_album.get("release_date") or "")
                    coincidencia_album = re.search(r"(?:19|20)\d{2}", fecha_album)
                    if coincidencia_album:
                        pista["anio"] = coincidencia_album.group(0)
                        if not pista.get("album"):
                            pista["album"] = str(datos_album.get("title") or "")
                        anio_actual = pista["anio"]
                        with bloqueo_diagnostico:
                            anios_diagnostico["respuestas"] += 1
                            anios_diagnostico["con_anio"] += 1
                        if anio_actual.startswith(decada_solicitada[:3]):
                            return
                except Exception as error_album:
                    app.logger.debug("No se pudo recuperar el año del álbum Deezer %s: %s", album_id, error_album)

            # Reutilizar el método de la web: consultar los catálogos español y
            # estadounidense y aceptar solo coincidencias fiables de artista y título.
            def consultar_itunes_decada(pais):
                parametros = urlencode({
                    "term": str(pista.get("artista") or "") + " " + str(pista.get("titulo") or ""),
                    "country": pais, "media": "music", "entity": "song", "limit": 50
                })
                try:
                    peticion = Request("https://itunes.apple.com/search?" + parametros,
                                       headers={"User-Agent": "MiRadarMusical/1.0"})
                    with urlopen(peticion, timeout=2.5) as respuesta:
                        datos_pais = json.loads(respuesta.read().decode("utf-8"))
                    with bloqueo_diagnostico:
                        anios_diagnostico["respuestas"] += 1
                    return datos_pais
                except Exception as error_pais:
                    with bloqueo_diagnostico:
                        anios_diagnostico["errores"] += 1
                    app.logger.debug("Recomendaciones: iTunes %s no respondió para una candidata: %s", pais, error_pais)
                    return {}

            try:
                with bloqueo_diagnostico:
                    anios_diagnostico["consultas"] += 2
                # Una caída regional no debe descartar la respuesta del otro catálogo.
                with ThreadPoolExecutor(max_workers=2) as executor_itunes:
                    consultas_itunes = list(executor_itunes.map(consultar_itunes_decada, ("es", "us")))
                resultados_itunes = []
                for datos_itunes in consultas_itunes:
                    resultados_itunes.extend(datos_itunes.get("results") or [])
                mejor = _coincidencia_itunes_segura(
                    pista.get("artista"), pista.get("titulo"), resultados_itunes
                )
                if mejor:
                    with bloqueo_diagnostico:
                        anios_diagnostico["coincidencias"] += 1
                    fecha_itunes = str(mejor.get("releaseDate") or "")
                    coincidencia = re.search(r"(?:19|20)\d{2}", fecha_itunes)
                    if coincidencia:
                        # Apple puede aportar un año distinto al de una reedición de Deezer.
                        pista["anio"] = coincidencia.group(0)
                        with bloqueo_diagnostico:
                            anios_diagnostico["con_anio"] += 1
                    if not pista.get("portada") and mejor.get("artworkUrl100"):
                        pista["portada"] = str(mejor["artworkUrl100"]).replace("100x100bb", "600x600bb")
                    if not pista.get("album"):
                        pista["album"] = str(mejor.get("collectionName") or "")
            except Exception as error:
                app.logger.debug("Recomendaciones: no se pudo recuperar año de iTunes: %s", error)
        # Consultar primero las canciones mejor puntuadas y ampliar por lotes de 40
        # hasta llenar la tanda o agotar el límite de consultas, no solo las primeras 60.
        consultadas = 0
        tamano_lote = 24
        # No contar MusicBrainz para decidir si ya hay suficientes resultados:
        # esas canciones sirven de respaldo, pero no prueban afinidad con la biblioteca.
        resultados_personalizados = [
            p for p in candidatos_ordenados
            if p.get("fuente_recomendacion") != "MusicBrainz"
            and p.get("anio") and p["anio"].startswith(decada_solicitada[:3])
        ]
        with ThreadPoolExecutor(max_workers=12) as executor:
            while consultadas < max_consultas_anio and len(resultados_personalizados) < objetivo_resultados:
                lote = candidatas_para_anio[consultadas:min(consultadas + tamano_lote, max_consultas_anio)]
                list(executor.map(completar_anio_decada, lote))
                consultadas += len(lote)
                resultados_personalizados = [
                    p for p in candidatos_ordenados
                    if p.get("fuente_recomendacion") != "MusicBrainz"
                    and p.get("anio") and p["anio"].startswith(decada_solicitada[:3])
                ]
                if len(resultados_personalizados) >= objetivo_resultados:
                    break

        ordenadas = [p for p in candidatos_ordenados
                     if p.get("anio") and p["anio"].startswith(decada_solicitada[:3])]
        distribucion_anios = {}
        ejemplos_anios = []
        for pista_con_anio in candidatos_ordenados:
            anio_recuperado = str(pista_con_anio.get("anio") or "")
            if anio_recuperado:
                distribucion_anios[anio_recuperado[:3] + "0s"] = distribucion_anios.get(anio_recuperado[:3] + "0s", 0) + 1
                if len(ejemplos_anios) < 8:
                    ejemplos_anios.append(
                        str(pista_con_anio.get("artista") or "") + " — " +
                        str(pista_con_anio.get("titulo") or "") + " (" + anio_recuperado + ")"
                    )
        app.logger.warning(
            "Recomendaciones por década resultado: década=%s, candidatas=%s, consultas_itunes=%s, respuestas_totales=%s, coincidencias_itunes_fiables=%s, años_recuperados=%s, errores_itunes=%s, resultados_de_la_decada=%s, distribucion_anios=%s, ejemplos=%s",
            decada_solicitada, len(candidatos_ordenados),
            anios_diagnostico["consultas"], anios_diagnostico["respuestas"],
            anios_diagnostico["coincidencias"], anios_diagnostico["con_anio"],
            anios_diagnostico["errores"], len(ordenadas),
            distribucion_anios, ejemplos_anios
        )
    else:
        ordenadas = list(candidatos.values())
    # En búsquedas por década solo quedan recomendaciones derivadas de la biblioteca.
    # No se añaden rellenos genéricos de catálogos externos.
    try:
        semilla_azar = int(request.args.get("azar") or "0")
    except (TypeError, ValueError):
        semilla_azar = 0
    me_gusta_artista, no_gusta_artista, guardadas_artista = {}, {}, {}
    for voto_guardado in votos_usuario.values():
        clave_artista_voto = normalizar_texto(voto_guardado.get("artista"))
        destino_voto = me_gusta_artista if voto_guardado.get("v") == 1 else no_gusta_artista
        destino_voto[clave_artista_voto] = destino_voto.get(clave_artista_voto, 0) + 1
    llaves_guardadas = set()
    for g in guardadas_usuario:
        clave_artista_guardada = normalizar_texto(g.get("artista"))
        guardadas_artista[clave_artista_guardada] = guardadas_artista.get(clave_artista_guardada, 0) + 1
        me_gusta_artista[clave_artista_guardada] = me_gusta_artista.get(clave_artista_guardada, 0) + 1
        llaves_guardadas.add(_llave_voto(g.get("artista"), g.get("titulo")))
    semillas_guardadas = {normalizar_texto(g.get("artista")) for g in guardadas_usuario}
    semillas_megusta = {normalizar_texto(v.get("artista")) for v in votos_usuario.values() if v.get("v") == 1}

    def _descartada_por_voto(pista):
        artista_pista = normalizar_texto(pista.get("artista"))
        llave_pista = _llave_voto(pista.get("artista"), pista.get("titulo"))
        if llave_pista in votos_usuario or llave_pista in llaves_guardadas:
            return True  # ya la has guardado o descartado: no se repite
        if ya_en_coleccion(pista.get("titulo"), pista.get("artista")):
            return True  # ya está en Mi música (aunque cambie un paréntesis o « - Remastered »)
        return no_gusta_artista.get(artista_pista, 0) >= 2 and me_gusta_artista.get(artista_pista, 0) == 0

    ordenadas = [p for p in ordenadas if not _descartada_por_voto(p)]
    if decada_solicitada:
        # Deduplicar por pareja artista+título, nunca por artista solamente:
        # se permiten varios temas del mismo artista si son canciones distintas.
        unicas = {}
        for pista in ordenadas:
            llave = (clave(pista.get("artista") or ""), clave(pista.get("titulo") or ""))
            if llave in existentes or llave in unicas:
                continue
            unicas[llave] = pista
        ordenadas = list(unicas.values())
        random.Random(semilla_azar).shuffle(ordenadas)
    else:
        total_biblioteca_pistas = max(1, len(biblioteca))
        conteo_generos = {}
        for datos_artista in artistas.values():
            for nombre_genero, cantidad in datos_artista["generos"].items():
                conteo_generos[nombre_genero.casefold()] = conteo_generos.get(nombre_genero.casefold(), 0) + cantidad
        ordenadas.sort(key=lambda p: (-p["puntuacion"], clave(p["artista"]), clave(p["titulo"])))

        def peso_final(pista):
            # Bonus si es de un artista que ya escuchas y si encaja con tus géneros más frecuentes.
            artista_n = normalizar_texto(pista.get("artista"))
            canciones_del_artista = artistas.get(clave(pista.get("artista") or ""), {}).get("total", 0)
            bonus_artista = 25 * min(1.0, math.log1p(canciones_del_artista) / math.log1p(30)) if canciones_del_artista else 0
            afinidad = conteo_generos.get(str(pista.get("genero") or "").casefold(), 0) / total_biblioteca_pistas
            bonus_genero = 30 * min(1.0, afinidad * 4)
            # Guardar pesa mucho; «me gusta», algo. También cuenta si la sugerencia nace de ellas.
            n_guardadas = guardadas_artista.get(artista_n, 0)
            n_megusta = max(0, me_gusta_artista.get(artista_n, 0) - n_guardadas)
            bonus_gustos = 45 * min(3, n_guardadas) + 15 * min(3, n_megusta)
            origenes = {normalizar_texto(x) for x in str(pista.get("relacionado_con") or "").split(" + ")}
            if origenes & semillas_guardadas:
                bonus_gustos += 40
            elif origenes & semillas_megusta:
                bonus_gustos += 15
            popularidad = _popularidad_combinada(pista)
            # Las más conocidas (Deezer + Last.fm + YouTube) pesan mucho más, sin cerrar la puerta a las menos conocidas.
            return (max(1.0, float(pista.get("puntuacion") or 0) + bonus_artista + bonus_genero + bonus_gustos) ** 1.6
                    * ((0.3 + popularidad) ** 8))

        # YouTube: visitas de las candidatas con más opciones de salir. Solo se consulta al pedir
        # una tanda nueva (en las páginas siguientes se usa lo ya guardado, para que no cambie el orden).
        try:
            previas = sorted(ordenadas, key=peso_final, reverse=True)
            _completar_vistas_youtube(previas[:40], consultar_nuevas=(inicio == 0 and time.time() - inicio_peticion < 15),
                                      max_consultas=24, limite_segundos=6.0)
            _completar_vistas_youtube([p for p in ordenadas if "vistas_youtube" not in p], consultar_nuevas=False)
        except Exception as error_yt:
            app.logger.info("Recomendaciones: popularidad de YouTube no disponible: %s", error_yt)
        pesos_finales = [peso_final(p) for p in ordenadas]
        ordenadas = _orden_ponderado(ordenadas, pesos_finales, semilla_azar)
    # Lo que ya te enseñé hace poco se aparta (14 días por vez que salió, hasta 56) y solo vuelve si faltan canciones.
    historial_rec = _historial_recomendadas()
    ahora_rec = time.time()

    def _en_reposo(pista):
        guardado_rec = historial_rec.get(_llave_voto(pista.get("artista"), pista.get("titulo")))
        if not isinstance(guardado_rec, dict) or guardado_rec.get("azar") == semilla_azar:
            return False
        return ahora_rec - float(guardado_rec.get("t") or 0) < 14 * 86400 * min(4, max(1, int(guardado_rec.get("n") or 1)))

    frescas = [p for p in ordenadas if not _en_reposo(p)]
    en_reposo = sorted((p for p in ordenadas if _en_reposo(p)),
                       key=lambda p: historial_rec[_llave_voto(p.get("artista"), p.get("titulo"))]["t"])
    ordenadas = _diversificar_recomendaciones(frescas + en_reposo)
    pagina_final = ordenadas[inicio:inicio + 10]
    try:
        _registrar_recomendadas(pagina_final, semilla_azar)
    except Exception:
        pass
    return jsonify({"canciones": pagina_final, "generos": generos,
                    "total_candidatas": len(ordenadas), "total_biblioteca": len(biblioteca),
                    "inicio": inicio, "decada": decada_solicitada, "fuente": fuente_final,
                    "aviso": "Se prioriza la similitud entre canciones de Last.fm cuando está configurado; Deezer completa los datos disponibles. Si no, se usan artistas relacionados de Deezer. Las canciones de tu biblioteca se excluyen."})


def _coincidencia_itunes_segura(artista, titulo, resultados):
    """Selecciona una grabación de Apple solo si artista y título coinciden con suficiente seguridad."""
    artista_objetivo = normalizar_texto(str(artista or ""))
    titulo_objetivo = normalizar_texto(str(titulo or ""))
    mejor = None
    mejor_puntuacion = -1.0

    for item in resultados or []:
        artista_catalogo = normalizar_texto(str(item.get("artistName") or ""))
        titulo_catalogo = normalizar_texto(str(item.get("trackName") or ""))
        if not artista_catalogo or not titulo_catalogo:
            continue

        similitud_artista = difflib.SequenceMatcher(
            None, artista_objetivo, artista_catalogo
        ).ratio()
        similitud_titulo = difflib.SequenceMatcher(
            None, titulo_objetivo, titulo_catalogo
        ).ratio()
        artista_exacto = artista_catalogo == artista_objetivo
        titulo_exacto = titulo_catalogo == titulo_objetivo

        # Una coincidencia parcial solo se admite si el texto compartido es
        # suficientemente largo; evita confundir títulos cortos o canciones distintas.
        titulo_contenido = (
            len(titulo_objetivo) >= 8 and
            (titulo_objetivo in titulo_catalogo or titulo_catalogo in titulo_objetivo)
        )
        if not (
            (artista_exacto or similitud_artista >= 0.90) and
            (titulo_exacto or similitud_titulo >= 0.82 or
             (titulo_contenido and similitud_titulo >= 0.78))
        ):
            continue

        puntuacion = (
            (1.0 if artista_exacto else similitud_artista) * 0.45 +
            (1.0 if titulo_exacto else similitud_titulo) * 0.55
        )
        if puntuacion > mejor_puntuacion:
            mejor = item
            mejor_puntuacion = puntuacion

    return mejor


@app.get("/api/recomendaciones/datos")
def api_recomendaciones_datos():
    """Completa portada y año con una coincidencia prudente en Apple/iTunes."""
    artista = (request.args.get("artista") or "").strip()
    titulo = (request.args.get("titulo") or "").strip()
    if not artista or not titulo:
        return jsonify({"error": "Faltan artista o título."}), 400

    try:
        resultados = []
        # Consultar España y Estados Unidos en paralelo: la página cancela la
        # petición tras 7 segundos y dos consultas secuenciales podían superar ese límite.
        from concurrent.futures import ThreadPoolExecutor

        def consultar_itunes(pais):
            parametros = urlencode({
                "term": artista + " " + titulo,
                "country": pais,
                "media": "music",
                "entity": "song",
                "limit": 50
            })
            peticion = Request(
                "https://itunes.apple.com/search?" + parametros,
                headers={"User-Agent": "MiRadarMusical/1.0"}
            )
            with urlopen(peticion, timeout=5) as respuesta:
                return json.loads(respuesta.read().decode("utf-8"))

        with ThreadPoolExecutor(max_workers=2) as executor:
            consultas = list(executor.map(consultar_itunes, ("es", "us")))
        # Priorizar España para que, si ambas tiendas tienen la misma grabación,
        # prevalezca su ficha local; Estados Unidos sirve como catálogo adicional.
        for datos in consultas:
            resultados.extend(datos.get("results") or [])

        mejor = _coincidencia_itunes_segura(artista, titulo, resultados)
        if not mejor:
            return jsonify({"anio": "", "portada": "", "album": ""})

        fecha = str(mejor.get("releaseDate") or "")
        coincidencia = re.search(r"(?:19|20)\d{2}", fecha)
        imagen = str(mejor.get("artworkUrl100") or "").replace("100x100bb", "600x600bb")
        if imagen.startswith("http://"):
            imagen = "https://" + imagen[7:]
        if not imagen.startswith("https://"):
            imagen = ""

        return jsonify({
            "anio": coincidencia.group(0) if coincidencia else "",
            "portada": imagen,
            "album": str(mejor.get("collectionName") or "")
        })
    except Exception as error:
        app.logger.info(
            "Recomendaciones: no se pudo completar año/portada con iTunes: %s", error
        )
        return jsonify({"anio": "", "portada": "", "album": ""})

@app.get("/mi-musica")
def pagina_mi_musica():
    return (BASE / "mimusica.html").read_text(encoding="utf-8")


@app.get("/api/mi-musica")
def api_mi_musica():
    return jsonify(_biblioteca_completa())


@app.get("/artistas")
def pagina_artistas():
    html = (BASE / "index.html").read_text(encoding="utf-8")
    return html.replace("</body>", BOTON_HTML + LIMPIAR_CONTROLES_HTML + "\n</body>")

@app.get("/api/artistas")
def artistas():
    return jsonify(_artistas_radar_completos())


def normalizar_texto(valor):
    valor = unicodedata.normalize("NFKD", str(valor or ""))
    valor = "".join(c for c in valor if not unicodedata.combining(c))
    return " ".join("".join(
        c.lower() if c.isalnum() else " " for c in valor
    ).split())


_cache_coleccion = {"mtime": None, "indice": {}}


def _clave_titulo_coleccion(titulo):
    """Título normalizado y sin lo que va entre paréntesis/corchetes ni tras « - » (remaster, version...)."""
    texto = str(titulo or "")
    texto = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", " ", texto)
    texto = re.split(r"\s+-\s+", texto)[0]
    return normalizar_texto(texto)


def _indice_coleccion():
    """Índice {título normalizado: {artistas normalizados}} de mi_musica.json (se recarga si el archivo cambia)."""
    ruta = BASE / "mi_musica.json"
    try:
        mtime = ruta.stat().st_mtime
    except OSError:
        return {}
    extras_guardados = _ajuste_leer("mi_musica_extra", [])
    version = (mtime, len(extras_guardados) if isinstance(extras_guardados, list) else 0)
    if _cache_coleccion["mtime"] == version:
        return _cache_coleccion["indice"]
    indice = {}
    try:
        biblioteca = _biblioteca_completa()
    except (OSError, json.JSONDecodeError):
        return {}
    for pista in biblioteca if isinstance(biblioteca, list) else []:
        artista = normalizar_texto(pista.get("artista"))
        if not artista:
            continue
        # Los invitados van en el título («... (feat. Bruno Mars)»): también cuentan como artistas.
        artistas_pista = {artista}
        for invitados in re.findall(r"\((?:feat\.?|ft\.?)\s*([^)]*)\)", str(pista.get("titulo") or ""), re.IGNORECASE):
            artistas_pista.update(a for a in (normalizar_texto(x) for x in invitados.split(",")) if a)
        for clave in {normalizar_texto(pista.get("titulo")), _clave_titulo_coleccion(pista.get("titulo"))}:
            if clave:
                indice.setdefault(clave, set()).update(artistas_pista)
    _cache_coleccion["mtime"] = version
    _cache_coleccion["indice"] = indice
    return indice


def ya_en_coleccion(titulo, *artistas):
    """True si la canción (título + alguno de los artistas dados) ya está en Mi música."""
    indice = _indice_coleccion()
    if not indice:
        return False
    objetivos = [a for a in (normalizar_texto(x) for x in artistas) if a]
    if not objetivos:
        return False
    for clave in {normalizar_texto(titulo), _clave_titulo_coleccion(titulo)}:
        for artista_local in indice.get(clave, ()):
            for objetivo in objetivos:
                if artista_local == objetivo or objetivo in artista_local or artista_local in objetivo:
                    return True
    return False


@app.get("/api/audius/buscar")
def buscar_audio_audius():
    titulo = (request.args.get("titulo") or "").strip()
    artista = (request.args.get("artista") or "").strip()
    if not titulo or not artista:
        return jsonify({"error": "Falta el título o el artista."}), 400

    consulta = f"{titulo} {artista}"
    url = "https://api.audius.co/v1/tracks/search?" + urlencode({
        "query": consulta,
        "limit": 15,
        "app_name": "MiRadarMusical"
    })
    try:
        peticion = Request(
            url,
            headers={"User-Agent": "MiRadarMusical/1.0", "Accept": "application/json"}
        )
        with urlopen(peticion, timeout=12) as respuesta:
            datos = json.loads(respuesta.read().decode("utf-8"))
        pistas = datos.get("data", [])
        objetivo_titulo = normalizar_texto(titulo)
        objetivo_artista = normalizar_texto(artista)
        clasificadas = []
        for pista in pistas:
            id_pista = pista.get("id")
            titulo_pista = pista.get("title") or ""
            artista_pista = (pista.get("user") or {}).get("name") or pista.get("artist_name") or ""
            if not id_pista or not titulo_pista or not artista_pista:
                continue
            t = normalizar_texto(titulo_pista)
            a = normalizar_texto(artista_pista)
            sim_titulo = difflib.SequenceMatcher(None, objetivo_titulo, t).ratio()
            sim_artista = difflib.SequenceMatcher(None, objetivo_artista, a).ratio()
            if objetivo_titulo == t:
                sim_titulo = 1.0
            if objetivo_artista == a:
                sim_artista = 1.0
            puntuacion = sim_titulo * 0.65 + sim_artista * 0.35
            if objetivo_titulo and (objetivo_titulo in t or t in objetivo_titulo):
                puntuacion += 0.12
            if objetivo_artista and (objetivo_artista in a or a in objetivo_artista):
                puntuacion += 0.12
            if pista.get("duration", 0) >= 120:
                puntuacion += 0.02
            clasificadas.append({
                "id": str(id_pista),
                "titulo": titulo_pista,
                "artista": artista_pista,
                "duracion": pista.get("duration"),
                "url": pista.get("permalink") and ("https://audius.co" + pista.get("permalink")),
                "streamUrl": "https://api.audius.co/v1/tracks/" + str(id_pista) + "/stream?" + urlencode({"app_name": "MiRadarMusical"}),
                "puntuacion": puntuacion
            })
        clasificadas.sort(key=lambda x: x["puntuacion"], reverse=True)
        return jsonify({"resultados": clasificadas[:8], "fuente": "Audius"})
    except Exception:
        return jsonify({"error": "Audius no está disponible ahora o no tiene coincidencias para esta canción."}), 502


# --- Muestras de 30 s servidas a través del propio servidor -------------------
# Las direcciones de Deezer caducan al poco tiempo y algunos navegadores o
# bloqueadores no cargan directamente sus CDN; el reproductor mostraba entonces
# «Failed to load because no supported source was found». Por eso el servidor
# comprueba que el audio responde y lo retransmite desde /api/muestra/audio.
_HOSTS_MUESTRA = ("dzcdn.net", "deezer.com", "mzstatic.com", "apple.com")
_CACHE_MUESTRAS = {}
_CACHE_MUESTRAS_SEGUNDOS = 600


def _host_muestra_permitido(url):
    try:
        partes = urlparse(str(url or ""))
    except ValueError:
        return False
    host = (partes.hostname or "").lower()
    return partes.scheme in ("http", "https") and any(
        host == h or host.endswith("." + h) for h in _HOSTS_MUESTRA
    )


def _abrir_muestra(url, rango=None, timeout=8):
    """Abre el audio de una muestra y comprueba que realmente es audio."""
    if not _host_muestra_permitido(url):
        raise ValueError("Origen de audio no permitido.")
    cabeceras = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
        "Accept": "audio/*,*/*;q=0.8",
    }
    if rango:
        cabeceras["Range"] = rango
    respuesta = urlopen(Request(url, headers=cabeceras), timeout=timeout)
    tipo = (respuesta.headers.get("Content-Type") or "").lower()
    if respuesta.status not in (200, 206) or not (
        tipo.startswith("audio/") or "octet-stream" in tipo or "mpeg" in tipo or "mp4" in tipo
    ):
        respuesta.close()
        raise ValueError("La muestra no devolvió audio (" + (tipo or "sin tipo") + ").")
    return respuesta


def _muestra_responde(url):
    try:
        _abrir_muestra(url, rango="bytes=0-1", timeout=6).close()
        return True
    except Exception as error:
        app.logger.info("Muestra no disponible (%s): %s", url[:80], error)
        return False


def _url_proxy_muestra(url, titulo="", artista=""):
    return "/api/muestra/audio?" + urlencode({"u": url, "titulo": titulo or "", "artista": artista or ""})


@app.get("/api/muestra")
def muestra_musical():
    """Busca muestras de 30 segundos y permite versiones alternativas verificadas."""
    titulo = (request.args.get("titulo") or "").strip()
    artista = (request.args.get("artista") or "").strip()
    datos, codigo = _resolver_muestra(titulo, artista)
    if codigo == 200:
        datos = dict(datos)
        datos["previewDirecto"] = datos["previewUrl"]
        datos["previewUrl"] = _url_proxy_muestra(datos["previewUrl"], titulo, artista)
    return jsonify(datos), codigo


@app.get("/api/muestra/audio")
def audio_muestra():
    """Retransmite la muestra; si la dirección guardada ha caducado, busca otra."""
    url = (request.args.get("u") or "").strip()
    titulo = (request.args.get("titulo") or "").strip()
    artista = (request.args.get("artista") or "").strip()
    rango = request.headers.get("Range")
    clave = (normalizar_texto(titulo), normalizar_texto(artista))

    respuesta = None
    intentadas = []
    cache = _CACHE_MUESTRAS.get(clave)
    for candidata in (url, cache[1] if cache and time.time() - cache[0] < _CACHE_MUESTRAS_SEGUNDOS else ""):
        if not candidata or candidata in intentadas:
            continue
        intentadas.append(candidata)
        try:
            respuesta = _abrir_muestra(candidata, rango)
            break
        except Exception as error:
            app.logger.info("No se pudo abrir la muestra guardada: %s", error)
    if respuesta is None and titulo and artista:
        _CACHE_MUESTRAS.pop(clave, None)
        datos, codigo = _resolver_muestra(titulo, artista)
        nueva = datos.get("previewUrl") if codigo == 200 else ""
        if nueva and nueva not in intentadas:
            try:
                respuesta = _abrir_muestra(nueva, rango)
            except Exception as error:
                app.logger.info("Tampoco se pudo abrir la muestra nueva: %s", error)
    if respuesta is None:
        return jsonify({"error": "No se ha podido cargar el audio de la muestra."}), 404

    def generar():
        try:
            while True:
                bloque = respuesta.read(64 * 1024)
                if not bloque:
                    break
                yield bloque
        finally:
            respuesta.close()

    cabeceras = {"Cache-Control": "no-store"}
    for nombre in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
        valor = respuesta.headers.get(nombre)
        if valor:
            cabeceras[nombre] = valor
    return Response(stream_with_context(generar()), status=respuesta.status, headers=cabeceras)


def _resolver_muestra(titulo, artista):
    """Devuelve (datos, código HTTP) con una muestra cuyo audio se ha comprobado."""
    titulo = (titulo or "").strip()
    artista = (artista or "").strip()
    if not titulo or not artista:
        return {"error": "Falta el título o el artista."}, 400

    # Separa la canción de los añadidos habituales en títulos de vídeos o ediciones.
    titulo_sin_lanzamiento = re.sub(
        r"\s*[-–—]\s*(?:single|ep|album)\s*$|\s*\((?:single|ep|album)\)\s*$",
        "", titulo, flags=re.IGNORECASE
    ).strip() or titulo
    titulo_base = re.sub(
        r"\s*\((?=[^)]*(?:live|en directo|from|acoustic|acústic|remix|remaster|version|versión|edit|sped up|slowed|instrumental|karaoke))[^)]*\)\s*$",
        "", titulo_sin_lanzamiento, flags=re.IGNORECASE
    ).strip()
    titulo_base = re.sub(
        r"\s*[-–—]\s*(?:live(?:\s+from\s+.*)?|en directo|acoustic|acústic|remix|remaster(?:ed)?|radio edit|sped up|slowed|instrumental|karaoke)\s*$",
        "", titulo_base, flags=re.IGNORECASE
    ).strip() or titulo_sin_lanzamiento

    variantes_titulo = list(dict.fromkeys(
        normalizar_texto(x) for x in (titulo_sin_lanzamiento, titulo_base) if x
    ))
    artista_objetivo = normalizar_texto(artista)
    artistas_objetivo = [
        normalizar_texto(x) for x in re.split(
            r"\s*(?:,|&|\bfeat\.?\b|\bft\.?\b|\bfeaturing\b|\bx\b|\bcon\b)\s*",
            artista, flags=re.IGNORECASE
        ) if normalizar_texto(x)
    ] or [artista_objetivo]

    consultas = list(dict.fromkeys([
        f"{artista} {titulo_sin_lanzamiento}",
        f"{artistas_objetivo[0]} {titulo_base}",
        titulo_base
    ]))

    def buscar_en_catalogo(url, fuente):
        peticion = Request(
            url,
            headers={"User-Agent": "MiRadarMusical/1.0", "Accept": "application/json"}
        )
        with urlopen(peticion, timeout=8) as respuesta:
            datos = json.loads(respuesta.read().decode("utf-8"))

        resultados = datos.get("data", []) if fuente == "Deezer" else datos.get("results", [])
        mejor = None
        mejor_puntuacion = 0.0

        for resultado in resultados:
            if fuente == "Deezer":
                preview = resultado.get("preview")
                titulo_original = resultado.get("title")
                artista_original = (resultado.get("artist") or {}).get("name")
                enlace = resultado.get("link")
            else:
                preview = resultado.get("previewUrl")
                titulo_original = resultado.get("trackName")
                artista_original = resultado.get("artistName")
                enlace = resultado.get("trackViewUrl")

            titulo_resultado = normalizar_texto(titulo_original)
            artista_resultado = normalizar_texto(artista_original)
            if not preview or not titulo_resultado or not artista_resultado:
                continue

            similitud_titulo = max(
                difflib.SequenceMatcher(None, variante, titulo_resultado).ratio()
                for variante in variantes_titulo
            )
            if any(
                variante and (variante in titulo_resultado or titulo_resultado in variante)
                for variante in variantes_titulo
            ):
                similitud_titulo = max(similitud_titulo, 0.94)

            # Compara cada colaborador por separado: un catálogo puede mostrar
            # solo al artista principal aunque la ficha de origen liste varios.
            similitud_artista = max(
                difflib.SequenceMatcher(None, candidato, artista_resultado).ratio()
                for candidato in artistas_objetivo
            )
            if any(
                candidato and (
                    candidato in artista_resultado or artista_resultado in candidato
                )
                for candidato in artistas_objetivo
            ):
                similitud_artista = max(similitud_artista, 0.90)

            # Si se solicitó un directo, prioriza una grabación que también
            # esté etiquetada como directo; la versión de estudio queda de respaldo.
            pedido_directo = any(
                marca in normalizar_texto(titulo)
                for marca in ("live", "en directo", "from")
            )
            resultado_directo = any(
                marca in titulo_resultado
                for marca in ("live", "en directo")
            )
            if pedido_directo and not resultado_directo:
                similitud_titulo *= 0.94

            puntuacion = similitud_titulo * 0.65 + similitud_artista * 0.35
            if puntuacion > mejor_puntuacion:
                mejor_puntuacion = puntuacion
                mejor = {
                    "previewUrl": preview,
                    "trackViewUrl": enlace,
                    "titulo": titulo_original,
                    "artista": artista_original,
                    "fuente": fuente,
                    "_similitud_titulo": similitud_titulo,
                    "_similitud_artista": similitud_artista
                }

        if (
            not mejor or mejor_puntuacion < 0.76
            or mejor["_similitud_titulo"] < 0.72
            or mejor["_similitud_artista"] < 0.60
        ):
            return None

        mejor.pop("_similitud_titulo", None)
        mejor.pop("_similitud_artista", None)
        return mejor

    errores = []
    sin_audio = []
    proveedores = [
        ("Deezer", "https://api.deezer.com/search?", "q", 50),
        ("Apple Music/iTunes", "https://itunes.apple.com/search?", "term", 50)
    ]

    for fuente, base_url, parametro, limite in proveedores:
        for consulta in consultas:
            parametros = {parametro: consulta, "limit": limite}
            if fuente != "Deezer":
                parametros.update({"country": "es", "media": "music", "entity": "song"})
            try:
                resultado = buscar_en_catalogo(
                    base_url + urlencode(parametros), fuente
                )
                if resultado and resultado["previewUrl"] in sin_audio:
                    continue
                if resultado and not _muestra_responde(resultado["previewUrl"]):
                    # La ficha existe pero su audio no carga: prueba la siguiente fuente.
                    sin_audio.append(resultado["previewUrl"])
                    continue
                if resultado:
                    # Si se pidió un directo y solo existe muestra de estudio,
                    # lo avisamos en la interfaz en vez de presentarlo como directo.
                    titulo_pedido = normalizar_texto(titulo)
                    titulo_encontrado = normalizar_texto(resultado.get("titulo"))
                    pedido_directo = any(
                        marca in titulo_pedido
                        for marca in ("live", "en directo", "from")
                    )
                    encontrado_directo = any(
                        marca in titulo_encontrado
                        for marca in ("live", "en directo")
                    )
                    if pedido_directo and not encontrado_directo:
                        resultado["nota"] = (
                            "Se ha encontrado la versión de estudio; no es la grabación en directo."
                        )
                    _CACHE_MUESTRAS[(normalizar_texto(titulo), normalizar_texto(artista))] = (
                        time.time(), resultado["previewUrl"]
                    )
                    return {**resultado, "duracion": 30}, 200
            except Exception:
                if fuente not in errores:
                    errores.append(fuente)

    if len(errores) == 2:
        return {
            "error": "No se ha podido consultar Deezer ni Apple Music/iTunes ahora mismo."
        }, 502

    if sin_audio:
        return {
            "error": "Encontré la canción, pero ni Deezer ni Apple Music/iTunes sirven ahora mismo su audio de muestra."
        }, 404

    return {
        "error": "No he encontrado una muestra de 30 segundos que coincida con seguridad en Deezer ni en Apple Music/iTunes."
    }, 404

def _vistas_a_numero(texto):
    """«12.345.678 visualizaciones», «1,2 M de visualizaciones», «345 mil visualizaciones» -> número."""
    t_ = str(texto or "").lower()
    m = re.search(r"(\d[\d.,]*)\s*(millones|millón|mill|mil|m|k)?(?![a-z])", t_)
    if not m:
        return 0
    numero, sufijo = m.group(1), (m.group(2) or "")
    factor = 1000000 if sufijo in ("millones", "millón", "mill", "m") else (1000 if sufijo in ("mil", "k") else 1)
    try:
        if factor > 1:
            return int(float(numero.replace(",", ".")) * factor)
        return int(re.sub(r"[^\d]", "", numero) or 0)
    except ValueError:
        return 0


def _formato_vistas(n):
    if n >= 1000000:
        return ("%.1f" % (n / 1000000)).replace(".", ",") + " M vis."
    if n >= 1000:
        return str(n // 1000) + " mil vis."
    return str(n) + " vis." if n else ""


def _youtube_resultados(consulta, timeout=12):
    """Resultados de una búsqueda de YouTube: [{titulo, canal, url, vistas}]."""
    url = "https://www.youtube.com/results?" + urlencode({"search_query": consulta})
    peticion = Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.7"
    })
    with urlopen(peticion, timeout=timeout) as respuesta:
        pagina = respuesta.read().decode("utf-8", errors="replace")
    pos = pagina.find("ytInitialData")
    if pos < 0:
        raise ValueError("YouTube no ha devuelto los resultados esperados.")
    inicio = pagina.find("{", pos)
    if inicio < 0:
        raise ValueError("No se encontraron datos de búsqueda.")
    profundidad = 0
    dentro_cadena = False
    escape = False
    fin = None
    for i in range(inicio, len(pagina)):
        c = pagina[i]
        if dentro_cadena:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                dentro_cadena = False
            continue
        if c == '"':
            dentro_cadena = True
        elif c == "{":
            profundidad += 1
        elif c == "}":
            profundidad -= 1
            if profundidad == 0:
                fin = i + 1
                break
    if fin is None:
        raise ValueError("Los resultados de YouTube estaban incompletos.")
    datos = json.loads(pagina[inicio:fin])

    encontrados = []
    vistos = set()

    def texto_de(objeto):
        if not isinstance(objeto, dict):
            return ""
        return objeto.get("simpleText") or "".join(tramo.get("text", "") for tramo in objeto.get("runs", []))

    # Bloques de la página que NO son resultados de la búsqueda («Otros usuarios también vieron»,
    # «Para ti», Shorts, búsquedas relacionadas…). Traen vídeos con millones de visitas de
    # otras canciones, que al ordenar por visualizaciones se colaban los primeros.
    bloques_ajenos = {
        "shelfRenderer", "reelShelfRenderer", "richShelfRenderer", "horizontalCardListRenderer",
        "secondarySearchContainerRenderer", "gridShelfViewModel", "shortsLockupViewModel",
    }

    def recorrer(obj):
        if isinstance(obj, dict):
            if any(k in obj for k in bloques_ajenos):
                return
            video = obj.get("videoRenderer")
            if isinstance(video, dict):
                video_id = video.get("videoId")
                if video_id and video_id not in vistos:
                    titulo_texto = texto_de(video.get("title", {}))
                    canal_texto = texto_de(video.get("ownerText") or video.get("longBylineText") or {})
                    vistas = _vistas_a_numero(texto_de(video.get("viewCountText") or video.get("shortViewCountText") or {}))
                    if titulo_texto:
                        vistos.add(video_id)
                        encontrados.append({
                            "titulo": titulo_texto,
                            "canal": canal_texto or "Canal desconocido",
                            "url": "https://www.youtube.com/watch?v=" + video_id,
                            "vistas": vistas
                        })
            for valor in obj.values():
                recorrer(valor)
        elif isinstance(obj, list):
            for valor in obj:
                recorrer(valor)

    recorrer(datos)
    return encontrados


_CACHE_BUSQUEDAS_YOUTUBE = {}
_CANDADO_BUSQUEDAS_YOUTUBE = threading.Lock()
_HORAS_CACHE_BUSQUEDAS_YOUTUBE = 72


def _youtube_resultados_api(consulta, clave, timeout=12, extra=None):
    """Lo mismo que _youtube_resultados, pero con la API oficial de YouTube.
    Gasta 101 unidades de cuota por búsqueda (search.list = 100, videos.list = 1)."""
    url = "https://www.googleapis.com/youtube/v3/search?" + urlencode({
        "part": "snippet",
        "q": consulta,
        "type": "video",
        "maxResults": 25,
        "regionCode": "ES",
        "relevanceLanguage": "es",
        "key": clave,
        **(extra or {}),
    })
    with urlopen(Request(url, headers={"Accept": "application/json"}), timeout=timeout) as respuesta:
        datos = json.loads(respuesta.read().decode("utf-8"))
    videos = []
    for item in datos.get("items", []):
        video_id = (item.get("id") or {}).get("videoId")
        snippet = item.get("snippet") or {}
        if video_id and snippet.get("title"):
            videos.append({
                "titulo": html.unescape(snippet.get("title") or ""),
                "canal": html.unescape(snippet.get("channelTitle") or "") or "Canal desconocido",
                "url": "https://www.youtube.com/watch?v=" + video_id,
                "vistas": 0,
                "_id": video_id,
            })
    if videos:
        # Visualizaciones (search.list no las da): una sola llamada de 1 unidad para todos.
        try:
            url_v = "https://www.googleapis.com/youtube/v3/videos?" + urlencode({
                "part": "statistics",
                "id": ",".join(v["_id"] for v in videos),
                "key": clave,
            })
            with urlopen(Request(url_v, headers={"Accept": "application/json"}), timeout=timeout) as respuesta:
                estad = json.loads(respuesta.read().decode("utf-8"))
            vistas = {it.get("id"): int((it.get("statistics") or {}).get("viewCount") or 0)
                      for it in estad.get("items", [])}
            for v in videos:
                v["vistas"] = vistas.get(v["_id"], 0)
        except Exception as error:
            app.logger.warning("YouTube API: no se pudieron leer las visualizaciones: %s", error)
    for v in videos:
        v.pop("_id", None)
    return videos


def _buscar_en_youtube(base):
    """Busca con la API oficial si hay YOUTUBE_API_KEY (con caché); si no, o si falla, como antes."""
    clave = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
    llave = normalizar_texto(base)
    ahora = time.time()
    with _CANDADO_BUSQUEDAS_YOUTUBE:
        guardado = _CACHE_BUSQUEDAS_YOUTUBE.get(llave)
    if guardado and ahora - guardado[1] < _HORAS_CACHE_BUSQUEDAS_YOUTUBE * 3600:
        return [dict(v) for v in guardado[0]]
    if clave:
        try:
            # Una sola búsqueda (no dos) para que la cuota diaria llegue al doble de canciones.
            resultados = _youtube_resultados_api(base, clave)
            if resultados:
                with _CANDADO_BUSQUEDAS_YOUTUBE:
                    if len(_CACHE_BUSQUEDAS_YOUTUBE) > 2000:
                        _CACHE_BUSQUEDAS_YOUTUBE.clear()
                    _CACHE_BUSQUEDAS_YOUTUBE[llave] = (resultados, ahora)
                return [dict(v) for v in resultados]
        except HTTPError as error:
            detalle = ""
            try:
                detalle = error.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            app.logger.warning("YouTube API: error %s %s", error.code, detalle)
        except Exception as error:
            app.logger.warning("YouTube API: %s", error)
    # Sin clave o con la API fallando (p. ej. cuota agotada): leer la página de resultados.
    consulta_letra = base if re.search(r"\b(letra|lyrics?)\b", base, re.IGNORECASE) else base + " letra lyrics"
    consulta_oficial = base + " oficial official"
    resultados = []
    with EJECUTOR_HILOS(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(_youtube_resultados, q_) for q_ in (consulta_letra, consulta_oficial)]
        for futuro in futuros:
            try:
                resultados.extend(futuro.result())
            except Exception as error:
                app.logger.warning("Búsqueda en la página de YouTube fallida: %s", error)
    return resultados


@app.get("/api/youtube/buscar")
def buscar_videos_youtube():
    """Candidatos de YouTube: primero los vídeos con letra, luego los oficiales y el resto, cada grupo por visualizaciones."""
    titulo = (request.args.get("titulo") or "").strip()
    artista = (request.args.get("artista") or "").strip()
    # «No Me Hables de Amor - Single», «Canción (Remastered 2011)»… -> solo el nombre de la canción;
    # esos añadidos estropeaban la búsqueda en YouTube.
    titulo = _titulo_para_buscar(titulo)
    base = " ".join(x for x in (artista, titulo) if x).strip()
    if not base:
        return jsonify({"error": "Falta el título o el artista."}), 400
    consulta_letra = base if re.search(r"\b(letra|lyrics?)\b", base, re.IGNORECASE) else base + " letra lyrics"
    resultados_por_consulta = [_buscar_en_youtube(base)]
    fusion = []
    ids_vistos = set()
    for lista in resultados_por_consulta:
        for video in lista:
            if video["url"] not in ids_vistos:
                ids_vistos.add(video["url"])
                fusion.append(video)
    if not fusion:
        return jsonify({"error": "YouTube no devolvió vídeos para esa búsqueda. Puedes probar otra vez más tarde."}), 502

    # Solo vídeos de esa canción: si el título del vídeo no contiene el de la canción,
    # suele ser otra canción del mismo artista (y con muchas visitas se colaba arriba).
    # Además tiene que salir el artista (en el título o en el canal); si no, suele ser
    # una versión de otra persona o una canción distinta con el mismo nombre.
    coincidentes = _videos_de_la_cancion(fusion, artista, titulo)

    def grupo(video):
        return _tipo_video_youtube(video, artista)

    if coincidentes:
        fusion = coincidentes
        fusion.sort(key=lambda v: (grupo(v), -v["vistas"]))
    else:
        # Nada coincide con seguridad: se respeta el orden de relevancia de YouTube
        # (ordenar por visitas subiría los vídeos más famosos, no los de esta canción).
        # Nada coincide con seguridad: en vez de vídeos de otras canciones, un enlace
        # a la búsqueda en YouTube para elegir a mano.
        return jsonify({"consulta": base, "letras": [], "oficiales": [], "resultados": [{
            "titulo": "🔎 Buscar «" + base + "» en YouTube",
            "canal": "No he encontrado un vídeo que sea seguro de esta canción",
            "url": "https://www.youtube.com/results?" + urlencode({"search_query": base}),
            "vistas": 0,
        }]})

    def formatear(v):
        etiqueta = {0: "con letra", 1: "oficial"}.get(grupo(v), "")
        extras = " · ".join(x for x in (v["canal"], _formato_vistas(v["vistas"]), etiqueta) if x)
        return {"titulo": v["titulo"], "canal": extras, "url": v["url"], "vistas": v["vistas"]}

    salida = [formatear(v) for v in fusion[:10]]
    # Dos pestañas en «Descargar»: con letra y oficiales, cada una de la más vista a la menos.
    letras = [formatear(v) for v in fusion if grupo(v) == 0][:10]
    oficiales = [formatear(v) for v in fusion if grupo(v) == 1][:10]
    return jsonify({"consulta": consulta_letra, "resultados": salida,
                    "letras": letras, "oficiales": oficiales})


def _titulo_para_buscar(titulo):
    """Quita « - Single», « - EP», « - Remastered…» y lo que va entre paréntesis/corchetes de versión."""
    texto = str(titulo or "").strip()
    texto = re.sub(r"\s+-\s+(single|ep|[áa]lbum|album version|radio edit|remaster(ed)?\b.*|\d{4} remaster.*)$", "", texto, flags=re.IGNORECASE)
    texto = re.sub(r"\s*[\(\[][^\)\]]*\b(single|ep|remaster(ed)?|versi[oó]n|version|edit|mix|live|en directo|feat\.?|ft\.?|with|con)\b[^\)\]]*[\)\]]", "", texto, flags=re.IGNORECASE)
    return texto.strip() or str(titulo or "").strip()


def _videos_de_la_cancion(videos, artista, titulo):
    """Vídeos cuyo título contiene el de la canción (como palabras completas) y que nombran
    al artista en el título o el canal. Si ninguno nombra al artista, basta con el título."""
    titulo_limpio = re.split(r"\s+(?:feat\.?|ft\.?|featuring)\s+", str(titulo or ""), maxsplit=1, flags=re.IGNORECASE)[0]
    nucleo = _clave_titulo_coleccion(titulo_limpio) or normalizar_texto(titulo)
    if not nucleo:
        return []
    artistas = []
    for parte in re.split(r",|&| feat\.? | ft\.? | x | y | and |/", str(artista or ""), flags=re.IGNORECASE):
        n = normalizar_texto(parte)
        if n and n not in artistas:
            artistas.append(n)

    def contiene(texto, trozo):
        return (" " + trozo + " ") in (" " + texto + " ") or \
            trozo.replace(" ", "") in texto.replace(" ", "") and len(trozo) >= 6

    con_titulo = [v for v in videos if contiene(normalizar_texto(v.get("titulo")), nucleo)]
    if not artistas:
        return con_titulo
    con_artista = []
    for v in con_titulo:
        texto_v = normalizar_texto(v.get("titulo")) + " " + normalizar_texto(
            re.sub(r"\s*-\s*(topic|tema)\s*$", "", str(v.get("canal") or ""), flags=re.IGNORECASE))
        if any(contiene(texto_v, a) for a in artistas):
            con_artista.append(v)
    return con_artista or con_titulo


def _tipo_video_youtube(video, artista=""):
    """0 = vídeo con letra, 1 = oficial (videoclip, audio oficial, VEVO o canal del artista), 2 = otro."""
    titulo_v = str(video.get("titulo") or "")
    canal_v = str(video.get("canal") or "")
    if re.search(r"\b(letra|lyrics?|lyric video)\b", titulo_v, re.IGNORECASE):
        return 0
    if re.search(r"\b(karaoke|cover|reacci[oó]n|reaction|tutorial|instrumental)\b", titulo_v, re.IGNORECASE):
        return 2
    if re.search(r"\b(oficial|official|vevo|videoclip)\b", titulo_v + " " + canal_v, re.IGNORECASE):
        return 1
    canal_n = normalizar_texto(re.sub(r"\s*-\s*(topic|tema)\s*$", "", canal_v, flags=re.IGNORECASE))
    if re.search(r"-\s*(topic|tema)\s*$", canal_v, re.IGNORECASE):
        return 1  # canal automático de YouTube Music con el audio oficial
    artista_n = normalizar_texto(artista)
    if artista_n and canal_n and (canal_n == artista_n or canal_n.replace(" ", "") == artista_n.replace(" ", "")):
        return 1  # publicado en el canal del propio artista
    return 2


def _json_externo(url, timeout=6):
    ahora = time.time()
    guardado = _CACHE_EXTERNA.get(url)
    if guardado and ahora - guardado[0] < _CACHE_EXTERNA_SEGUNDOS:
        return guardado[1]
    with urlopen(Request(url, headers={"User-Agent": "MiRadarMusical/1.0"}), timeout=timeout) as respuesta:
        datos = json.loads(respuesta.read().decode("utf-8"))
    if isinstance(datos, dict) and not datos.get("error"):
        if len(_CACHE_EXTERNA) > 4000:
            _CACHE_EXTERNA.clear()
        _CACHE_EXTERNA[url] = (ahora, datos)
    return datos


@app.get("/api/album/canciones")
def api_album_canciones():
    """Todas las canciones de un álbum (Apple Music/iTunes), con su muestra de 30 s."""
    artista = (request.args.get("artista") or "").strip()
    titulo = (request.args.get("titulo") or "").strip()
    identificador = (request.args.get("id") or "").strip()
    if not artista or not titulo:
        return jsonify({"error": "Faltan el artista y el título del álbum."}), 400
    titulo_limpio = re.sub(r"\s*-\s*(single|ep)\s*$", "", titulo, flags=re.IGNORECASE).strip()
    objetivo_artista = normalizar_texto(artista)
    objetivo_titulo = _clave_titulo_coleccion(titulo_limpio)
    try:
        coleccion = identificador[6:] if identificador.startswith("apple-") and identificador[6:].isdigit() else ""
        if not coleccion:
            for pais in ("es", "us"):
                datos = _json_externo("https://itunes.apple.com/search?" + urlencode({
                    "term": artista + " " + titulo_limpio, "media": "music", "entity": "album", "limit": 15, "country": pais}))
                for r in datos.get("results") or []:
                    nombre_album = _clave_titulo_coleccion(r.get("collectionName"))
                    artista_album = normalizar_texto(r.get("artistName"))
                    artista_ok = objetivo_artista in artista_album or artista_album in objetivo_artista
                    titulo_ok = nombre_album == objetivo_titulo or (
                        min(len(nombre_album), len(objetivo_titulo)) >= 4
                        and (nombre_album in objetivo_titulo or objetivo_titulo in nombre_album))
                    if r.get("collectionId") and artista_ok and titulo_ok:
                        coleccion = str(r["collectionId"])
                        break
                if coleccion:
                    break
        if not coleccion:
            return jsonify({"error": "No he encontrado las canciones de este álbum en Apple Music."}), 404
        datos = _json_externo("https://itunes.apple.com/lookup?" + urlencode({
            "id": coleccion, "entity": "song", "limit": 200, "country": "es"}))
        resultados = datos.get("results") or []
        album_info = next((r for r in resultados if r.get("wrapperType") == "collection"), {})
        canciones = []
        for r in resultados:
            if r.get("wrapperType") != "track" or not r.get("trackName"):
                continue
            canciones.append({
                "numero": int(r.get("trackNumber") or 0), "disco": int(r.get("discNumber") or 1),
                "titulo": r.get("trackName"), "artista": r.get("artistName") or artista,
                "previewUrl": r.get("previewUrl") or "", "trackViewUrl": r.get("trackViewUrl") or "",
                "anio": int(str(r.get("releaseDate") or "0000")[:4] or 0), "genero": r.get("primaryGenreName") or ""})
        if not canciones:
            return jsonify({"error": "Apple Music no devuelve canciones para este álbum."}), 404
        canciones.sort(key=lambda c: (c["disco"], c["numero"]))
        return jsonify({"album": album_info.get("collectionName") or titulo,
                        "portada": album_info.get("artworkUrl100") or "", "canciones": canciones})
    except Exception:
        return jsonify({"error": "No se han podido consultar las canciones del álbum ahora mismo."}), 502


@app.get("/api/publicaciones/preview")
def preview_publicacion():
    """Busca una muestra de Deezer para una publicación por artista y título."""
    artista = (request.args.get("artista") or "").strip()
    titulo = (request.args.get("titulo") or "").strip()
    if not artista or not titulo:
        return jsonify({"error": "Faltan artista o título de la publicación."}), 400
    try:
        consulta = urlencode({"q": artista + " " + titulo, "limit": 25})
        peticion = Request("https://api.deezer.com/search/track?" + consulta,
                           headers={"User-Agent": "MiRadarMusical/1.0"})
        with urlopen(peticion, timeout=4) as respuesta:
            datos = json.loads(respuesta.read().decode("utf-8"))
        objetivo_artista = normalizar_texto(artista)
        objetivo_titulo = normalizar_texto(titulo)
        mejor = None
        mejor_puntuacion = 0.0
        for pista in datos.get("data") or []:
            nombre_artista = normalizar_texto((pista.get("artist") or {}).get("name") or "")
            nombre_titulo = normalizar_texto(pista.get("title") or "")
            similitud_artista = difflib.SequenceMatcher(None, objetivo_artista, nombre_artista).ratio()
            similitud_titulo = difflib.SequenceMatcher(None, objetivo_titulo, nombre_titulo).ratio()
            if similitud_artista < 0.86 or similitud_titulo < 0.72:
                continue
            puntuacion = similitud_artista * 0.45 + similitud_titulo * 0.55
            if puntuacion > mejor_puntuacion:
                mejor, mejor_puntuacion = pista, puntuacion
        if mejor and mejor.get("preview"):
            return jsonify({"preview": _url_proxy_muestra(mejor.get("preview"), mejor.get("title") or titulo, artista),
                            "titulo": mejor.get("title") or titulo})

        # Si el título es un álbum/EP y no una canción, buscar el lanzamiento
        # y usar la primera pista con muestra disponible.
        consulta_album = urlencode({"q": artista + " " + titulo, "limit": 15})
        peticion_album = Request("https://api.deezer.com/search/album?" + consulta_album,
                                 headers={"User-Agent": "MiRadarMusical/1.0"})
        with urlopen(peticion_album, timeout=4) as respuesta_album:
            datos_album = json.loads(respuesta_album.read().decode("utf-8"))
        mejor_album = None
        puntuacion_album = 0.0
        for album in datos_album.get("data") or []:
            nombre_album = normalizar_texto(album.get("title") or "")
            nombre_artista = normalizar_texto((album.get("artist") or {}).get("name") or "")
            sim_artista = difflib.SequenceMatcher(None, objetivo_artista, nombre_artista).ratio()
            sim_titulo = difflib.SequenceMatcher(None, objetivo_titulo, nombre_album).ratio()
            if sim_artista < 0.86 or sim_titulo < 0.72:
                continue
            puntuacion = sim_artista * 0.45 + sim_titulo * 0.55
            if puntuacion > puntuacion_album:
                mejor_album, puntuacion_album = album, puntuacion
        if mejor_album and mejor_album.get("id"):
            peticion_pistas = Request(
                "https://api.deezer.com/album/" + str(mejor_album["id"]) + "/tracks",
                headers={"User-Agent": "MiRadarMusical/1.0"}
            )
            with urlopen(peticion_pistas, timeout=4) as respuesta_pistas:
                datos_pistas = json.loads(respuesta_pistas.read().decode("utf-8"))
            pista_preview = next((p for p in (datos_pistas.get("data") or []) if p.get("preview")), None)
            if pista_preview:
                return jsonify({"preview": _url_proxy_muestra(pista_preview["preview"], pista_preview.get("title") or titulo, artista),
                                "titulo": pista_preview.get("title") or titulo})
        return jsonify({"error": "Deezer no ofrece una muestra de 30 segundos para esta publicación."}), 404
    except Exception as error:
        app.logger.info("No se pudo buscar una muestra de publicación: %s", error)
        return jsonify({"error": "No se ha podido consultar la muestra ahora mismo."}), 502


@app.get("/api/publicaciones/<nombre>")
def publicaciones(nombre):
    if not DATOS_PATH.exists():
        return jsonify({"error": "Todavía no hay publicaciones guardadas"}), 404

    datos = json.loads(DATOS_PATH.read_text(encoding="utf-8"))
    artista = next(
        (
            v for v in datos.values()
            if v.get("nombre_musicbrainz", "").casefold() == nombre.casefold()
        ),
        None
    )

    if artista is None:
        return jsonify({"error": "Artista todavía no consultado"}), 404

    lista = list(artista.get("publicaciones", {}).values())
    solo_singles = (request.args.get("solo_singles") or "").strip().lower() in ("1", "true", "si", "sí")
    if solo_singles:
        lista = [p for p in lista if str(p.get("tipo") or "").strip().casefold() == "single"]

    # MusicBrainz puede devolver fechas con precisión distinta: YYYY, YYYY-MM
    # o YYYY-MM-DD. Comparamos sus componentes numéricos para que el orden
    # cronológico no dependa de una comparación textual de las fechas.
    def clave_fecha_publicacion(publicacion):
        fecha = str(publicacion.get("fecha") or "").strip()
        coincidencia = re.match(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", fecha)
        if not coincidencia:
            return (0, 0, 0, 0)
        anio, mes, dia = coincidencia.groups()
        return (1, int(anio), int(mes or 0), int(dia or 0))

    lista.sort(key=clave_fecha_publicacion, reverse=True)

    nombre_artista = artista.get("nombre_musicbrainz", nombre)
    recorte = [dict(p) for p in lista[:20]]
    for publicacion in recorte:
        publicacion["ya_tengo"] = ya_en_coleccion(
            publicacion.get("titulo"), nombre, nombre_artista, publicacion.get("artista")
        )
    return jsonify({
        "artista": nombre_artista,
        "total": len(lista),
        "solo_singles": solo_singles,
        "publicaciones": recorte
    })


_candado_estado = threading.Lock()
_estado_actualizacion = {"en_curso": False, "mensaje": "Actualización manual", "progreso": 0}



def _ejecutar_actualizacion():
    log_path = BASE / "actualizacion_diaria.log"
    raiz = BASE.parent
    try:
        detector = BASE / "detector.py"
        preparar = BASE / "preparar_portada.py"
        origen = raiz / "portada.json"
        destino = BASE / "portada.json"

        with log_path.open("a", encoding="utf-8", errors="replace") as log:
            log.write("\n==== Actualización completa manual ====\n")
            proceso = subprocess.Popen(
                [sys.executable, str(detector), "--all"],
                cwd=str(raiz), stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="replace", bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            total = 0
            for linea in proceso.stdout:
                log.write(linea)
                log.flush()
                m = re.search(r"\[(\d+)/(\d+)\]\s+Consultando", linea)
                if m:
                    hecho, total = int(m.group(1)), int(m.group(2))
                    porcentaje = min(85, int(85 * hecho / max(total, 1)))
                    with _candado_estado:
                        _estado_actualizacion["progreso"] = porcentaje
                        _estado_actualizacion["mensaje"] = f"Consultando artistas: {hecho} de {total}"

            codigo = proceso.wait()
            if codigo:
                raise RuntimeError("El detector falló. Consulta actualizacion_diaria.log.")

            with _candado_estado:
                _estado_actualizacion["progreso"] = 87
                _estado_actualizacion["mensaje"] = "Preparando el radar..."

            resultado = subprocess.run(
                [sys.executable, str(preparar)], cwd=str(raiz),
                stdout=log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            if resultado.returncode:
                raise RuntimeError("No se pudo preparar el radar. Consulta el registro.")
            shutil.copy2(origen, destino)

            for numero, tipo in enumerate(("los40", "canal-fiesta", "youtube"), 1):
                with _candado_estado:
                    _estado_actualizacion["progreso"] = 87 + numero * 4
                    _estado_actualizacion["mensaje"] = f"Actualizando lista {numero} de 3: {tipo}"
                try:
                    lista = actualizar_lista(tipo)
                    log.write(f"Lista {tipo}: {lista.get('mensaje', '')}\n")
                    log.flush()
                    if lista.get("error"):
                        with _candado_estado:
                            _estado_actualizacion["mensaje"] = f"Advertencia en {tipo}: {lista.get('mensaje', 'error')}"
                except Exception as error_lista:
                    log.write(f"Error actualizando {tipo}: {error_lista}\n")
                    log.flush()
                    with _candado_estado:
                        _estado_actualizacion["mensaje"] = f"Advertencia en {tipo}: {error_lista}"

        # La fecha solo cambia cuando detector y preparación del radar terminan bien.
        fecha_actualizacion = datetime.now(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y, %H:%M")
        (BASE / "ultima_actualizacion.txt").write_text(fecha_actualizacion, encoding="utf-8")
        with _candado_estado:
            _estado_actualizacion.update(
                en_curso=False, progreso=100,
                mensaje="Actualización completa finalizada."
            )
    except Exception as error:
        with _candado_estado:
            _estado_actualizacion.update(
                en_curso=False,
                mensaje="Actualización fallida: " + str(error)
            )



def _clave_resumen(tipo, nombre, artista=""):
    def normalizar(valor):
        valor = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode("ascii").upper()
        return re.sub(r"[^A-Z0-9]+", " ", valor).strip()
    return "|".join((tipo, normalizar(nombre), normalizar(artista)))


@app.get("/api/resumenes-disponibles")
def api_resumenes_disponibles():
    ruta = BASE / "resumenes_musicales.json"
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        items = datos.get("items", {}) if isinstance(datos, dict) else {}
        claves = [
            k for k, v in items.items()
            if isinstance(v, dict) and v.get("encontrado") and len(str(v.get("resumen") or "").strip()) >= 100
            and str(v.get("fuente_tipo") or "").casefold() == "gemini"
        ]
        return jsonify({"claves": claves, "actualizado": datos.get("actualizado")})
    except (OSError, json.JSONDecodeError, AttributeError):
        return jsonify({"claves": [], "actualizado": None})



def _normalizar_nombre_musical(valor):
    valor = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode("ascii").casefold()
    return re.sub(r"[^a-z0-9]+", " ", valor).strip()


def _buscar_fallback_musical(tipo, nombre, artista=""):
    """Busca un resumen existente en Last.fm; MusicBrainz no se trata como biografía."""
    clave = (os.environ.get("LASTFM_API_KEY") or "").strip()
    if not clave:
        return None
    cabeceras = {"User-Agent": "MiRadarMusical/1.0 (catalogo musical)"}
    try:
        params = {"method": "artist.getinfo" if tipo == "artista" else "track.getinfo",
                  "api_key": clave, "format": "json", "lang": "es", "autocorrect": "1"}
        if tipo == "artista":
            params["artist"] = nombre
        else:
            params.update({"track": nombre, "artist": artista})
        req = Request("https://ws.audioscrobbler.com/2.0/?" + urlencode(params), headers=cabeceras)
        with urlopen(req, timeout=8) as resp:
            datos = json.loads(resp.read().decode("utf-8"))
        entidad = datos.get("artist") if tipo == "artista" else datos.get("track")
        wiki = (entidad or {}).get("bio" if tipo == "artista" else "wiki") or {}
        texto = re.sub(r"<[^>]+>", " ", str(wiki.get("content") or wiki.get("summary") or ""))
        texto = re.sub(r"\s+", " ", texto).strip()
        texto = re.sub(r"Read more on Last.fm.*$", "", texto, flags=re.I).strip()
        if len(texto) < 100:
            return None
        # Last.fm suele entregar un extracto corto; no lo presentamos como biografía
        # completa si no alcanza una extensión mínimamente útil.
        return {
            "encontrado": True,
            "resumen": texto[:2400],
            "biografia": texto[:2400] if tipo == "artista" else "",
            "informacion": texto[:2400] if tipo == "cancion" else "",
            "fuentes": [{"titulo": "Last.fm", "url": "https://www.last.fm/"}],
            "fuente_tipo": "lastfm",
            "fuente": "Last.fm"
        }
    except Exception as error:
        app.logger.info("Last.fm no disponible para %s: %s", nombre, error)
        return None


def _buscar_gemini_musical(tipo, nombre, artista=""):
    """Genera una ficha en español con Gemini sin búsqueda web."""
    clave = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if not clave:
        return None, "Falta configurar GEMINI_API_KEY en las variables de entorno del servicio."

    # Se usa generación de texto sin Google Search para evitar la cuota de búsqueda,
    # que no está disponible en el nivel gratuito para los modelos Gemini 3.x.
    modelo = "gemini-3.6-flash"
    entidad = f"la canción «{nombre}» de {artista}" if tipo == "cancion" else f"el artista «{nombre}»"
    if tipo == "artista":
        instrucciones = (
            "Escribe una biografía informativa y concreta en español que incluya, cuando lo sepas, "
            "su nombre real, fecha y lugar de nacimiento, comienzos, salto a la fama, principales "
            "éxitos, estilo musical, colaboraciones y evolución profesional. "
            "Termina con una curiosidad interesante y prudente."
        )
    else:
        instrucciones = (
            "Explica qué canción es, quién la compuso e interpreta, cuándo y en qué álbum se publicó "
            "si lo sabes, su estilo, contexto, recepción e impacto. Distingue la versión original "
            "de las versiones posteriores y termina con una curiosidad relevante si la conoces."
        )
    prompt = (
        f"Prepara una ficha musical útil sobre {entidad}. {instrucciones} "
        "Escribe en español natural entre 180 y 250 palabras. Organiza la respuesta con los "
        "encabezados «Biografía» (o «Sobre la canción») y «Curiosidad». "
        "No tienes búsqueda web disponible: usa solo datos de tu conocimiento general, no inventes "
        "fechas, cifras, anécdotas ni fuentes y omite los detalles de los que no estés seguro. "
        "Si no conoces una curiosidad fiable, indícalo en una sola frase y desarrolla el resto de la ficha. "
        "No incluyas enlaces ni digas que has consultado fuentes externas."
    )
    # La API Interactions es la vía recomendada para los modelos actuales de Gemini.
    # store=False evita que Google conserve esta consulta en el historial de interacciones.
    cuerpo = {
        "model": "gemini-3.6-flash",
        "input": prompt,
        "store": False,
        "generation_config": {"max_output_tokens": 2500, "thinking_level": "minimal"}
    }
    url = "https://generativelanguage.googleapis.com/v1beta/interactions"
    req = Request(
        url,
        data=json.dumps(cuerpo, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": clave,
                 "User-Agent": "MiRadarMusical/1.0"},
        method="POST"
    )
    try:
        # Reintenta brevemente los errores 503 de saturación temporal de Google.
        respuesta = None
        for intento in range(3):
            try:
                req_intento = req
                if intento == 2:
                    # Último intento con una petición más simple (sin ajuste de razonamiento).
                    cuerpo_simple = dict(cuerpo)
                    cuerpo_simple["generation_config"] = {"max_output_tokens": 2500}
                    req_intento = Request(
                        url, data=json.dumps(cuerpo_simple, ensure_ascii=False).encode("utf-8"),
                        headers={"Content-Type": "application/json", "x-goog-api-key": clave,
                                 "User-Agent": "MiRadarMusical/1.0"}, method="POST")
                with urlopen(req_intento, timeout=45) as resp:
                    respuesta = json.loads(resp.read().decode("utf-8"))
                break
            except HTTPError as error:
                if error.code not in (500, 502, 503, 504) or intento == 2:
                    raise
                error.close()
                time.sleep(1 + intento * 2)
        if respuesta is None:
            return None, "Gemini no ha devuelto una respuesta. Inténtalo de nuevo."

        estado = str(respuesta.get("status") or "").lower()
        if estado == "incomplete":
            return None, "Gemini ha empezado la ficha, pero la respuesta ha quedado incompleta. Inténtalo de nuevo; no mostraremos una biografía cortada."
        if estado in ("failed", "cancelled"):
            return None, "Gemini no ha podido terminar la ficha. Inténtalo de nuevo."

        # La estructura de Interactions puede variar: extraemos todos los bloques de texto
        # sin depender de una única forma concreta de "steps" u "output".
        textos = []
        fuentes = []
        urls_vistas = set()

        def extraer_textos(obj):
            if isinstance(obj, dict):
                texto = obj.get("text")
                if isinstance(texto, str) and texto.strip():
                    textos.append(texto.strip())
                for clave_obj, valor_obj in obj.items():
                    if clave_obj not in ("text", "annotations"):
                        extraer_textos(valor_obj)
            elif isinstance(obj, list):
                for elemento in obj:
                    extraer_textos(elemento)

        extraer_textos(respuesta.get("steps") or respuesta.get("output") or [])
        resumen = "\n\n".join(dict.fromkeys(textos)).strip()
        if not resumen:
            resumen = str(respuesta.get("output_text") or "").strip()

        # Conserva enlaces anotados si el proveedor los incluye, aunque esta petición no usa búsqueda.
        def extraer_fuentes(obj):
            if isinstance(obj, dict):
                for anotacion in obj.get("annotations") or []:
                    if not isinstance(anotacion, dict):
                        continue
                    enlace = str(anotacion.get("url") or "").strip()
                    titulo = str(anotacion.get("title") or "Fuente consultada").strip()
                    if enlace.startswith("https://") and enlace not in urls_vistas:
                        urls_vistas.add(enlace)
                        fuentes.append({"titulo": titulo[:160], "url": enlace})
                for clave_obj, valor_obj in obj.items():
                    if clave_obj != "annotations":
                        extraer_fuentes(valor_obj)
            elif isinstance(obj, list):
                for elemento in obj:
                    extraer_fuentes(elemento)

        extraer_fuentes(respuesta)
        if not fuentes:
            # Algunas respuestas pueden incluir las anotaciones en la salida resumida.
            for bloque in respuesta.get("content") or []:
                if not isinstance(bloque, dict):
                    continue
                for anotacion in bloque.get("annotations") or []:
                    if not isinstance(anotacion, dict):
                        continue
                    enlace = str(anotacion.get("url") or "").strip()
                    titulo = str(anotacion.get("title") or "Fuente consultada").strip()
                    if enlace.startswith("https://") and enlace not in urls_vistas:
                        urls_vistas.add(enlace)
                        fuentes.append({"titulo": titulo[:160], "url": enlace})
                        if len(fuentes) >= 5:
                            break
        if len(resumen) < 80:
            return None, "Gemini no devolvió suficiente texto para crear la ficha. Inténtalo de nuevo."
        return ({
            "encontrado": True,
            "nombre": nombre,
            "titulo": nombre,
            "resumen": resumen[:7000],
            "biografia": resumen if tipo == "artista" else "",
            "informacion": resumen if tipo == "cancion" else "",
            "fuentes": fuentes,
            "fuente_tipo": "gemini",
            "fuente": "Gemini (sin búsqueda web)",
            "motor": "gemini"
        }, None)
    except HTTPError as error:
        detalle = ""
        try:
            cuerpo_error = json.loads(error.read().decode("utf-8"))
            detalle = str((cuerpo_error.get("error") or {}).get("message") or "")
        except Exception:
            pass
        if error.code == 402:
            mensaje = "Gemini devuelve HTTP 402: la cuenta API puede necesitar saldo o facturación activa."
        elif error.code in (401, 403):
            mensaje = "Gemini no acepta la clave o el proyecto no tiene permiso para usar la API."
        elif error.code == 429:
            mensaje = (
                "Google ha rechazado la consulta por cuota o límite (HTTP 429). "
                + (f"Detalle de Google: {detalle[:450]}" if detalle else "Google no ha enviado más detalles.")
            )
        elif error.code == 400:
            mensaje = "Gemini ha rechazado los parámetros de la petición (HTTP 400)."
            if detalle:
                mensaje += f" Detalle de Google: {detalle[:450]}"
        else:
            mensaje = f"Gemini devuelve HTTP {error.code}."
            if detalle:
                mensaje += f" Detalle de Google: {detalle[:450]}"
        app.logger.warning("%s Detalle API: %s", mensaje, detalle[:500])
        return None, mensaje
    except Exception as error:
        app.logger.warning("No se pudo consultar Gemini para %s: %s", nombre, error)
        return None, "No se ha podido conectar con Gemini en este momento."


def _buscar_groq_musical(tipo, nombre, artista=""):
    """Genera una ficha musical en español con Groq como alternativa a Gemini."""
    clave = (os.environ.get("GROQ_API_KEY") or "").strip()
    if not clave:
        return None, "Gemini ha alcanzado su límite, pero falta configurar GROQ_API_KEY en Render."

    entidad = f"la canción «{nombre}» de {artista}" if tipo == "cancion" else f"el artista «{nombre}»"
    if tipo == "artista":
        instrucciones = (
            "Escribe una biografía informativa y concreta en español: comienzos, salto a la fama, "
            "éxitos, estilo musical, colaboraciones y evolución profesional cuando se conozcan. "
            "Termina con una curiosidad prudente si conoces una fiable."
        )
    else:
        instrucciones = (
            "Explica quién compuso e interpreta la canción, cuándo se publicó y en qué álbum si se sabe, "
            "su estilo, contexto, recepción e impacto. Distingue la versión original de versiones posteriores "
            "y termina con una curiosidad fiable si la conoces."
        )
    prompt = (
        f"Prepara una ficha musical útil sobre {entidad}. {instrucciones} "
        "Escribe en español natural entre 180 y 250 palabras. Usa los encabezados «Biografía» "
        "(o «Sobre la canción») y «Curiosidad». No inventes fechas, cifras, anécdotas ni fuentes; "
        "omite los detalles de los que no estés seguro. No incluyas enlaces ni afirmes haber consultado fuentes."
    )
    cuerpo = {
        "model": "openai/gpt-oss-120b",
        "messages": [
            {"role": "system", "content": "Eres un asistente especializado en música. Responde en español y sé prudente con los datos no verificados."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.4,
        "max_tokens": 1200
    }
    req = Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(cuerpo, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + clave,
                 "User-Agent": "MiRadarMusical/1.0"},
        method="POST"
    )
    try:
        with urlopen(req, timeout=35) as resp:
            respuesta = json.loads(resp.read().decode("utf-8"))
        resumen = str((((respuesta.get("choices") or [{}])[0].get("message") or {}).get("content")) or "").strip()
        if len(resumen) < 80:
            return None, "Groq no ha devuelto suficiente texto para crear la ficha."
        return ({
            "encontrado": True,
            "nombre": nombre,
            "titulo": nombre,
            "resumen": resumen[:7000],
            "biografia": resumen if tipo == "artista" else "",
            "informacion": resumen if tipo == "cancion" else "",
            "fuentes": [],
            "fuente_tipo": "groq",
            "fuente": "Groq (alternativa automática a Gemini)",
            "motor": "groq",
            "aviso_gemini": "Gemini ha alcanzado su límite o cuota; esta ficha se ha generado automáticamente con Groq."
        }, None)
    except HTTPError as error:
        detalle = ""
        try:
            cuerpo_error = json.loads(error.read().decode("utf-8"))
            detalle = str((cuerpo_error.get("error") or {}).get("message") or "")
        except Exception:
            pass
        app.logger.warning("Groq devuelve HTTP %s: %s", error.code, detalle[:400])
        if error.code == 429:
            mensaje = "Groq también ha alcanzado su límite de uso. Inténtalo más tarde."
        elif error.code in (401, 403):
            mensaje = "Groq no acepta la clave API configurada en Render."
        else:
            mensaje = f"Groq devuelve HTTP {error.code}." + (f" {detalle[:300]}" if detalle else "")
        return None, mensaje
    except Exception as error:
        app.logger.warning("No se pudo consultar Groq para %s: %s", nombre, error)
        return None, "No se ha podido conectar con Groq en este momento."



_candado_cache_resumen = threading.Lock()

@app.get("/api/resumen-musical")
def api_resumen_musical():
    """Entrega solo fichas de Gemini y conserva las respuestas entre sesiones."""
    tipo = (request.args.get("tipo") or "").strip().lower()
    nombre = re.sub(r"\s+", " ", (request.args.get("nombre") or "").strip())[:180]
    artista = re.sub(r"\s+", " ", (request.args.get("artista") or "").strip())[:180]
    if tipo not in ("artista", "cancion") or not nombre or (tipo == "cancion" and not artista):
        return jsonify({"encontrado": False, "motor": "ninguno", "fuente_tipo": "ninguna",
                        "error": "Falta el artista o la canción."}), 400

    clave_cache = _clave_resumen(tipo, nombre, artista)
    ruta_cache = BASE / "resumenes_musicales.json"
    with _candado_cache_resumen:
        try:
            datos_cache = json.loads(ruta_cache.read_text(encoding="utf-8"))
            guardado = (datos_cache.get("items") or {}).get(clave_cache)
            if isinstance(guardado, dict) and guardado.get("encontrado") and guardado.get("fuente_tipo") in ("gemini", "groq"):
                return jsonify(guardado)
        except (OSError, json.JSONDecodeError, AttributeError):
            pass

    resultado_gemini, error_gemini = _buscar_gemini_musical(tipo, nombre, artista)
    resultado_final = resultado_gemini
    error_final = error_gemini
    # El cambio automático a Groq se activa cuando Gemini devuelve HTTP 429 (cuota/límite).
    if not resultado_final and error_gemini and re.search(r"HTTP (429|5\d\d)", error_gemini):
        resultado_final, error_groq = _buscar_groq_musical(tipo, nombre, artista)
        if not resultado_final:
            error_final = (error_gemini + " " + (error_groq or "")).strip()

    if resultado_final:
        with _candado_cache_resumen:
            try:
                datos_cache = json.loads(ruta_cache.read_text(encoding="utf-8"))
                if not isinstance(datos_cache, dict):
                    datos_cache = {"items": {}}
            except (OSError, json.JSONDecodeError):
                datos_cache = {"items": {}}
            if not isinstance(datos_cache.get("items"), dict):
                datos_cache["items"] = {}
            datos_cache["items"][clave_cache] = resultado_final
            datos_cache["actualizado"] = datetime.now(ZoneInfo("Europe/Madrid")).isoformat()
            temporal = ruta_cache.with_suffix(".tmp")
            try:
                temporal.write_text(json.dumps(datos_cache, ensure_ascii=False, indent=2), encoding="utf-8")
                temporal.replace(ruta_cache)
            except OSError as error_cache:
                app.logger.warning("No se pudo guardar la ficha Gemini en caché: %s", error_cache)
                try:
                    temporal.unlink(missing_ok=True)
                except OSError:
                    pass
        return jsonify(resultado_final)

    mensaje = error_final or "Gemini no ha podido generar una ficha con fuentes verificables."
    app.logger.warning("No se generó ficha Gemini para %s (%s): %s", nombre, tipo, mensaje)
    return jsonify({"encontrado": False, "nombre": nombre, "titulo": nombre,
                    "fuente_tipo": "ninguna", "motor": "ninguno",
                    "aviso_gemini": mensaje, "error": mensaje, "fuentes": []}), 503

@app.get("/api/wikipedia")
def api_wikipedia():
    """Compatibilidad con páginas antiguas: redirige la consulta al endpoint exclusivo de Gemini."""
    # No usar caché ni lógica antigua: esta ruta no debe devolver MusicBrainz,
    # Last.fm ni Wikipedia aunque una versión anterior de la portada la solicite.
    return api_resumen_musical()


@app.get("/api/estado-actualizacion")
def estado_actualizacion():
    with _candado_estado:
        return jsonify(dict(_estado_actualizacion))



# Las acciones que lanzan actualizaciones tienen límite de frecuencia.
# Si ADMIN_ACTION_TOKEN está configurado, también exigen ese secreto en una cabecera.
_VENTANA_ACCIONES_SEGUNDOS = 600
_MAX_ACCIONES_POR_VENTANA = 10
_acciones_por_ip = {}
_candado_acciones_ip = threading.Lock()


def _comprobar_permiso_actualizacion():
    token_configurado = (os.environ.get("ADMIN_ACTION_TOKEN") or "").strip()
    token_recibido = (request.headers.get("X-Admin-Token") or "").strip()
    if token_configurado and (
        not token_recibido or not secrets.compare_digest(token_recibido, token_configurado)
    ):
        return jsonify({"error": "Esta acción requiere el token de administración."}), 401

    # En Render, la actualización completa queda bloqueada hasta configurar un token.
    if request.path == "/api/actualizar" and os.environ.get("RENDER") and not token_configurado:
        return jsonify({
            "error": "La actualización manual está desactivada hasta configurar ADMIN_ACTION_TOKEN en el entorno del servidor."
        }), 503

    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "desconocida").split(",")[0].strip()
    ahora = time.time()
    with _candado_acciones_ip:
        recientes = [t for t in _acciones_por_ip.get(ip, []) if ahora - t < _VENTANA_ACCIONES_SEGUNDOS]
        if len(recientes) >= _MAX_ACCIONES_POR_VENTANA:
            return jsonify({
                "error": "Se han solicitado demasiadas actualizaciones. Espera unos minutos antes de volver a intentarlo."
            }), 429
        recientes.append(ahora)
        _acciones_por_ip[ip] = recientes
        if len(_acciones_por_ip) > 1000:
            for clave_ip in list(_acciones_por_ip):
                _acciones_por_ip[clave_ip] = [
                    t for t in _acciones_por_ip[clave_ip]
                    if ahora - t < _VENTANA_ACCIONES_SEGUNDOS
                ]
                if not _acciones_por_ip[clave_ip]:
                    _acciones_por_ip.pop(clave_ip, None)
    return None


@app.post("/api/actualizar")
def actualizar_radar():
    permiso = _comprobar_permiso_actualizacion()
    if permiso:
        return permiso
    with _candado_estado:
        if _estado_actualizacion["en_curso"]:
            return jsonify({"error": "Ya hay una actualización en curso."}), 409
        _estado_actualizacion.update(
            en_curso=True, progreso=0,
            mensaje="Iniciando actualización de artistas..."
        )
    try:
        threading.Thread(target=_ejecutar_actualizacion, daemon=True).start()
        return jsonify({"en_curso": True, "mensaje": "Actualización conjunta iniciada."}), 202
    except Exception:
        with _candado_estado:
            _estado_actualizacion.update(en_curso=False, mensaje="No se pudo iniciar.")
        return jsonify({"error": "No se pudo iniciar la actualización."}), 500



# --- Actualización en GitHub (botón «Actualizar ahora» de la portada) ---
# En Render la actualización no puede hacerse en el propio servidor (tarda horas
# y los archivos se pierden en cada despliegue), así que el botón pide a GitHub
# que lance el flujo «Actualización diaria». Requiere la variable de entorno
# GITHUB_TOKEN: un token de GitHub con permiso «Actions: Read and write» sobre
# el repositorio.
_GITHUB_REPO = (os.environ.get("GITHUB_REPO") or "Maktub86/Mi-Radar-Musical").strip()
_GITHUB_FLUJO = "actualizacion-diaria.yml"
_cache_estado_github = {"momento": 0.0, "datos": None}
_candado_estado_github = threading.Lock()


def _token_github():
    return (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()


def _url_flujo_github():
    return f"https://github.com/{_GITHUB_REPO}/actions/workflows/{_GITHUB_FLUJO}"


def _github_api(ruta, metodo="GET", cuerpo=None):
    cabeceras = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "MiRadarMusical",
    }
    token = _token_github()
    if token:
        cabeceras["Authorization"] = "Bearer " + token
    datos = None
    if cuerpo is not None:
        datos = json.dumps(cuerpo).encode("utf-8")
        cabeceras["Content-Type"] = "application/json"
    peticion = Request(
        f"https://api.github.com/repos/{_GITHUB_REPO}{ruta}",
        data=datos, headers=cabeceras, method=metodo,
    )
    with urlopen(peticion, timeout=15) as respuesta:
        contenido = respuesta.read()
    return json.loads(contenido) if contenido else {}


def _ultima_ejecucion_github():
    datos = _github_api(f"/actions/workflows/{_GITHUB_FLUJO}/runs?per_page=10")
    for ejecucion in datos.get("workflow_runs") or []:
        # Las ejecuciones programadas que no tocan terminan en segundos y no
        # interesan; las manuales, las largas y las que siguen en marcha, sí.
        if ejecucion.get("status") != "completed" or ejecucion.get("event") == "workflow_dispatch":
            return ejecucion
        try:
            inicio = datetime.fromisoformat(str(ejecucion.get("run_started_at")).replace("Z", "+00:00"))
            fin = datetime.fromisoformat(str(ejecucion.get("updated_at")).replace("Z", "+00:00"))
            if (fin - inicio).total_seconds() > 300 or ejecucion.get("conclusion") != "success":
                return ejecucion
        except (TypeError, ValueError):
            continue
    return None


def _resumen_ejecucion(ejecucion):
    if not ejecucion:
        return {"en_curso": False, "estado": None}
    return {
        "en_curso": ejecucion.get("status") != "completed",
        "estado": ejecucion.get("status"),
        "resultado": ejecucion.get("conclusion"),
        "inicio": ejecucion.get("run_started_at") or ejecucion.get("created_at"),
        "fin": ejecucion.get("updated_at"),
        "url": ejecucion.get("html_url"),
    }


@app.get("/api/actualizar-github/estado")
def estado_actualizacion_github():
    ahora = time.time()
    with _candado_estado_github:
        if _cache_estado_github["datos"] and ahora - _cache_estado_github["momento"] < 30:
            return jsonify(_cache_estado_github["datos"])
    try:
        datos = _resumen_ejecucion(_ultima_ejecucion_github())
    except Exception:
        return jsonify({"en_curso": False, "estado": None, "error": "No se pudo consultar GitHub."})
    datos["configurado"] = bool(_token_github())
    datos["url_flujo"] = _url_flujo_github()
    with _candado_estado_github:
        _cache_estado_github.update(momento=ahora, datos=datos)
    return jsonify(datos)


@app.post("/api/actualizar-github")
def lanzar_actualizacion_github():
    permiso = _comprobar_permiso_actualizacion()
    if permiso:
        return permiso
    if not _token_github():
        return jsonify({
            "error": "Falta configurar GITHUB_TOKEN en el servidor. Mientras tanto puedes lanzarla desde GitHub con «Run workflow».",
            "url_flujo": _url_flujo_github(),
        }), 503
    try:
        actual = _ultima_ejecucion_github()
        if actual and actual.get("status") != "completed":
            return jsonify({"en_curso": True, "mensaje": "Ya hay una actualización en marcha.", **_resumen_ejecucion(actual)}), 409
        _github_api(f"/actions/workflows/{_GITHUB_FLUJO}/dispatches", "POST", {"ref": "main"})
    except HTTPError as error:
        mensaje = "GitHub rechazó la petición"
        if error.code in (401, 403, 404):
            mensaje += ": revisa que GITHUB_TOKEN sea válido y tenga permiso «Actions: Read and write»"
        return jsonify({"error": mensaje + ".", "url_flujo": _url_flujo_github()}), 502
    except Exception:
        return jsonify({"error": "No se pudo contactar con GitHub. Inténtalo de nuevo en un rato."}), 502
    with _candado_estado_github:
        _cache_estado_github.update(momento=0.0, datos=None)
    return jsonify({"en_curso": True, "mensaje": "Actualización lanzada en GitHub."}), 202


@app.get("/api/listas/<tipo>")
def api_lista_musical(tipo):
    if tipo not in ("los40", "canal-fiesta", "youtube"):
        return jsonify({"error": "Lista desconocida."}), 404
    return jsonify(cargar_lista(tipo))


@app.post("/api/listas/<tipo>/actualizar")
def api_actualizar_lista_musical(tipo):
    permiso = _comprobar_permiso_actualizacion()
    if permiso:
        return permiso
    if tipo not in ("los40", "canal-fiesta", "youtube"):
        return jsonify({"error": "Lista desconocida."}), 404
    resultado = actualizar_lista(tipo)
    if resultado.get("en_curso"):
        return jsonify(resultado), 409
    if resultado.get("error"):
        return jsonify(resultado), 502
    return jsonify(resultado)


# ---------- Buscar: cualquier artista o álbum, aunque no esté en el radar ----------
# Catálogo (artistas, álbumes, canciones, fechas): Deezer. Visualizaciones: YouTube.
_CLAVE_VISTAS_BUSCADOR = "vistas_buscador"
_DIAS_VISTAS_BUSCADOR = 7
_CACHE_VIDEOS_ARTISTA = {}
_CACHE_VIDEOS_ARTISTA_SEGUNDOS = 24 * 3600
_MARCAS_VERSION = ("remix", "live", "en directo", "en vivo", "acoustic", "acustico", "acustica", "instrumental",
                   "sped up", "slowed", "karaoke")


@app.get("/buscar")
def pagina_buscar():
    return (BASE / "buscar.html").read_text(encoding="utf-8")


def _deezer(ruta, **parametros):
    """Consulta el catálogo de Deezer (con la caché común). Lanza ValueError si Deezer devuelve un error."""
    datos = _json_externo("https://api.deezer.com/" + ruta + ("?" + urlencode(parametros) if parametros else ""))
    if not isinstance(datos, dict) or datos.get("error"):
        raise ValueError("Deezer no ha permitido la consulta.")
    return datos


def _en_paralelo(funcion, elementos, limite_segundos=9.0, hilos=8):
    """Resultados de funcion(elemento) en el mismo orden; None en los que fallan o tardan demasiado."""
    from concurrent.futures import wait
    elementos = list(elementos)
    if not elementos:
        return []
    ejecutor = EJECUTOR_HILOS(max_workers=hilos)
    futuros = [ejecutor.submit(funcion, e) for e in elementos]
    hechos, _ = wait(futuros, timeout=limite_segundos)
    ejecutor.shutdown(wait=False, cancel_futures=True)
    return [f.result() if f in hechos and not f.exception() else None for f in futuros]


def _fecha_deezer(valor):
    fecha = str(valor or "")
    return fecha if re.match(r"^(?:19|20)\d{2}-\d{2}-\d{2}$", fecha) else ""


def _album_buscador(album, artista=""):
    tipos = {"album": "Álbum", "single": "Single", "ep": "EP", "compile": "Recopilatorio"}
    return {
        "id": album.get("id"),
        "titulo": album.get("title") or "Sin título",
        "artista": (album.get("artist") or {}).get("name") or artista,
        "artista_id": (album.get("artist") or {}).get("id"),
        "portada": album.get("cover_medium") or album.get("cover") or "",
        "fecha": _fecha_deezer(album.get("release_date")),
        "tipo": tipos.get(str(album.get("record_type") or "").lower(), "Álbum"),
        "canciones": album.get("nb_tracks") or 0,
    }


def _cancion_buscador(pista, artista, album=None, fecha="", numero=0):
    album = album or pista.get("album") or {}
    nombre = (pista.get("artist") or {}).get("name") or artista
    titulo = pista.get("title") or "Sin título"
    return {
        "titulo": titulo,
        "artista": nombre,
        "album": album.get("title") or "",
        "album_id": album.get("id"),
        "portada": album.get("cover_medium") or "",
        "fecha": fecha,
        "popularidad": int(pista.get("rank") or 0),
        "numero": numero,
        "ya_tengo": ya_en_coleccion(titulo, nombre, artista),
    }


def _poner_vistas_guardadas(canciones):
    """Pone «vistas» (None = todavía sin consultar) con lo que ya se consultó en los últimos días."""
    guardadas = _ajuste_leer(_CLAVE_VISTAS_BUSCADOR, {})
    guardadas = guardadas if isinstance(guardadas, dict) else {}
    ahora = time.time()
    for cancion in canciones:
        dato = guardadas.get(_llave_voto(cancion["artista"], cancion["titulo"]))
        vigente = isinstance(dato, list) and len(dato) == 2 and ahora - float(dato[1] or 0) < _DIAS_VISTAS_BUSCADOR * 86400
        cancion["vistas"] = int(dato[0] or 0) if vigente else None
    return canciones


@app.get("/api/buscar")
def api_buscar():
    """Artistas y álbumes que coinciden con el texto."""
    texto = (request.args.get("q") or "").strip()[:120]
    if len(texto) < 2:
        return jsonify({"error": "Escribe al menos dos letras."}), 400
    datos_artistas, datos_albumes = _en_paralelo(
        lambda x: _deezer(x[0], q=texto, limit=x[1]), [("search/artist", 15), ("search/album", 40)])
    if datos_artistas is None and datos_albumes is None:
        return jsonify({"error": "No se ha podido consultar Deezer ahora mismo. Inténtalo otra vez."}), 502
    objetivo = normalizar_texto(texto)

    artistas_encontrados = [a for a in (datos_artistas or {}).get("data") or [] if a.get("id") and a.get("name")]
    # El nombre exacto primero; si varios se llaman igual, el que más seguidores tiene.
    artistas_encontrados.sort(key=lambda a: (0, -int(a.get("nb_fan") or 0)) if normalizar_texto(a["name"]) == objetivo else (1, 0))
    salida_artistas = [{
        "id": a["id"], "nombre": a["name"], "foto": a.get("picture_medium") or "",
        "seguidores": int(a.get("nb_fan") or 0), "albumes": int(a.get("nb_album") or 0),
    } for a in artistas_encontrados[:8]]

    salida_albumes, vistos = [], set()
    for album in (datos_albumes or {}).get("data") or []:
        ficha = _album_buscador(album)
        llave = _llave_voto(ficha["artista"], ficha["titulo"])
        if ficha["id"] and llave not in vistos:
            vistos.add(llave)
            salida_albumes.append(ficha)
    # Se respeta la relevancia de Deezer, pero los álbumes van antes que los singles.
    orden_tipo = {"Álbum": 0, "EP": 1, "Recopilatorio": 2, "Single": 3}
    salida_albumes.sort(key=lambda a: (normalizar_texto(a["titulo"]) != objetivo, orden_tipo.get(a["tipo"], 0)))

    abrir = None
    if salida_artistas and normalizar_texto(salida_artistas[0]["nombre"]) == objetivo and salida_artistas[0]["seguidores"] >= 1000:
        abrir = salida_artistas[0]["id"]
    return jsonify({"consulta": texto, "artistas": salida_artistas, "albumes": salida_albumes[:18], "abrir_artista": abrir})


@app.get("/api/buscar/canciones")
def api_buscar_canciones():
    """Canciones de cualquier artista que coinciden con el texto, en el orden de parecido de Deezer."""
    texto = (request.args.get("q") or "").strip()[:120]
    if len(texto) < 2:
        return jsonify({"error": "Escribe al menos dos letras."}), 400
    datos = _en_paralelo(lambda q: _deezer("search/track", q=q, limit=50), [texto])[0]
    if datos is None:
        return jsonify({"error": "No se ha podido consultar Deezer ahora mismo. Inténtalo otra vez."}), 502
    pistas, vistas = [], set()
    for pista in datos.get("data") or []:
        llave = _llave_voto((pista.get("artist") or {}).get("name"), pista.get("title"))
        if pista.get("title") and llave not in vistas:
            vistas.add(llave)
            pistas.append(pista)
    pistas = pistas[:30]
    # La búsqueda no trae la fecha: está en la ficha de cada disco.
    ids = list(dict.fromkeys((p.get("album") or {}).get("id") for p in pistas if (p.get("album") or {}).get("id")))
    fechas = {i: _fecha_deezer(d.get("release_date"))
              for i, d in zip(ids, _en_paralelo(lambda i: _deezer("album/" + str(i)), ids, 8)) if d}
    canciones = []
    for pista in pistas:
        cancion = _cancion_buscador(pista, "", None, fechas.get((pista.get("album") or {}).get("id")) or "")
        cancion["artista_id"] = (pista.get("artist") or {}).get("id")
        canciones.append(cancion)
    return jsonify({"consulta": texto, "canciones": _poner_vistas_guardadas(canciones)})


@app.get("/api/buscar/artista/<int:identificador>")
def api_buscar_artista(identificador):
    """Ficha de un artista: datos, discografía (lo último primero) y canciones con su fecha."""
    ruta = "artist/" + str(identificador)
    ficha, top, discos = _en_paralelo(lambda x: _deezer(x[0], **x[1]), [
        (ruta, {}), (ruta + "/top", {"limit": 50}), (ruta + "/albums", {"limit": 200})])
    if not ficha or not ficha.get("name"):
        return jsonify({"error": "No se ha podido cargar este artista ahora mismo. Inténtalo otra vez."}), 502
    nombre = ficha["name"]
    pistas = list((top or {}).get("data") or [])
    if len(pistas) < 10:
        # Deezer a veces da muy pocas canciones destacadas: se completa con la búsqueda.
        extra = (_en_paralelo(lambda q: _deezer("search/track", q=q, limit=100), [nombre], 6) or [None])[0] or {}
        ids = {p.get("id") for p in pistas}
        pistas += [p for p in extra.get("data") or []
                   if (p.get("artist") or {}).get("id") == identificador and p.get("id") not in ids]

    albumes, vistos = [], set()
    for album in sorted((discos or {}).get("data") or [], key=lambda a: _fecha_deezer(a.get("release_date")), reverse=True):
        disco = _album_buscador(album, nombre)
        llave = (normalizar_texto(disco["titulo"]), disco["tipo"])
        if disco["id"] and llave not in vistos:
            vistos.add(llave)
            albumes.append(disco)

    # Las canciones de lo último que ha sacado aún no suelen estar entre las destacadas: se añaden aparte.
    # De paso se averigua la fecha de los discos de otras personas en los que colabora.
    fechas = {a["id"]: a["fecha"] for a in albumes}
    recientes = [a["id"] for a in albumes if a["tipo"] != "Recopilatorio"][:6]
    ajenos = list(dict.fromkeys(
        (p.get("album") or {}).get("id") for p in pistas
        if (p.get("album") or {}).get("id") and not fechas.get((p.get("album") or {}).get("id"))))[:12]
    detalles = [d for d in _en_paralelo(lambda i: _deezer("album/" + str(i)), recientes + ajenos, 8) if d]
    generos = {}
    for detalle in detalles:
        fechas[detalle.get("id")] = _fecha_deezer(detalle.get("release_date"))
        if detalle.get("id") in recientes:
            for genero in ((detalle.get("genres") or {}).get("data") or [])[:1]:
                generos[genero.get("name")] = generos.get(genero.get("name"), 0) + 1

    canciones, vistas_titulo = [], set()

    def anadir(pista, album):
        cancion = _cancion_buscador(pista, nombre, album, fechas.get(album.get("id")) or "")
        # «Tema (feat. X)» y «Tema» son la misma; «Tema (Remix)» no.
        llave = normalizar_texto(re.sub(r"\s*[\(\[]\s*(?:feat|ft|with|con)\b[^\)\]]*[\)\]]", "", cancion["titulo"], flags=re.IGNORECASE))
        if llave and llave not in vistas_titulo:
            vistas_titulo.add(llave)
            canciones.append(cancion)

    for pista in pistas:
        anadir(pista, pista.get("album") or {})
    for detalle in sorted((d for d in detalles if d.get("id") in recientes),
                          key=lambda d: _fecha_deezer(d.get("release_date")), reverse=True):
        for pista in (detalle.get("tracks") or {}).get("data") or []:
            if len(canciones) < 80:
                anadir(pista, detalle)

    try:
        biblioteca = _biblioteca_completa()
    except (OSError, json.JSONDecodeError):
        biblioteca = []
    objetivo = normalizar_texto(nombre)
    tengo = sum(1 for p in biblioteca if isinstance(p, dict) and normalizar_texto(p.get("artista")) == objetivo) \
        if isinstance(biblioteca, list) else 0
    return jsonify({
        "id": identificador, "nombre": nombre, "foto": ficha.get("picture_big") or ficha.get("picture_medium") or "",
        "seguidores": int(ficha.get("nb_fan") or 0),
        "genero": max(generos, key=generos.get) if generos else "",
        "en_mi_musica": tengo, "albumes": albumes[:60], "total_albumes": len(albumes),
        "canciones": _poner_vistas_guardadas(canciones),
    })


@app.get("/api/buscar/album/<int:identificador>")
def api_buscar_album(identificador):
    """Todas las canciones de un álbum."""
    try:
        album = _deezer("album/" + str(identificador))
    except Exception:
        return jsonify({"error": "No se ha podido cargar este álbum ahora mismo. Inténtalo otra vez."}), 502
    ficha = _album_buscador(album)
    ficha["portada"] = album.get("cover_big") or ficha["portada"]
    generos = (album.get("genres") or {}).get("data") or []
    ficha["genero"] = (generos[0].get("name") or "") if generos else ""
    ficha["sello"] = album.get("label") or ""
    ficha["minutos"] = round(int(album.get("duration") or 0) / 60)
    ficha["lista"] = _poner_vistas_guardadas([
        _cancion_buscador(p, ficha["artista"], album, ficha["fecha"], n)
        for n, p in enumerate((album.get("tracks") or {}).get("data") or [], 1)])
    return jsonify(ficha)


def _videos_mas_vistos_artista(artista):
    """Vídeos más vistos de un artista en una sola consulta, para no gastar una búsqueda por canción.
    Con YOUTUBE_API_KEY cuesta 101 unidades de cuota; sin ella se lee la página de resultados."""
    llave = normalizar_texto(artista)
    guardado = _CACHE_VIDEOS_ARTISTA.get(llave)
    if guardado and time.time() - guardado[0] < _CACHE_VIDEOS_ARTISTA_SEGUNDOS:
        return guardado[1]
    videos = []
    clave = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
    if clave:
        try:
            videos = _youtube_resultados_api(artista, clave, timeout=8, extra={
                "order": "viewCount", "maxResults": 50, "videoCategoryId": "10"})
        except Exception as error:
            # Sin el texto del error: puede llevar la dirección con la clave.
            app.logger.warning("Buscar: la API de YouTube ha fallado (%s).", type(error).__name__)
    if not any(v.get("vistas") for v in videos):
        listas = _en_paralelo(lambda q: _youtube_resultados(q, timeout=7), [artista + " canciones", artista + " official video"], 8)
        videos = [v for lista in listas for v in (lista or [])]
    if videos:
        if len(_CACHE_VIDEOS_ARTISTA) > 200:
            _CACHE_VIDEOS_ARTISTA.clear()
        _CACHE_VIDEOS_ARTISTA[llave] = (time.time(), videos)
    return videos


def _repartir_vistas(videos, canciones, artista):
    """{posición de la canción: visualizaciones del vídeo más visto}. Cada vídeo cuenta solo para la canción
    que mejor encaja: «Love Story» no debe sumar en «Love», ni un remix en la canción original."""
    def marcas(texto):
        return {m for m in _MARCAS_VERSION if (" " + m + " ") in (" " + texto + " ")}

    preparadas = []
    for i, cancion in enumerate(canciones):
        completo = normalizar_texto(cancion["titulo"])
        nucleo = _clave_titulo_coleccion(cancion["titulo"]) or completo
        nombres = {normalizar_texto(artista), normalizar_texto(cancion["artista"])} - {""}
        if nucleo:
            preparadas.append((i, nucleo, marcas(completo), nombres))
    resultado = {}
    for video in videos:
        original = str(video.get("titulo") or "")
        titulo_v = normalizar_texto(original)
        canal_v = normalizar_texto(video.get("canal"))
        if re.search(r"\b(karaoke|cover|reaction|reaccion|tutorial|mix|full album|album completo|playlist)\b", titulo_v):
            continue
        marcas_v = marcas(titulo_v)
        trozos = {normalizar_texto(re.split(r"\b(?:feat|ft)\b", t, flags=re.IGNORECASE)[0])
                  for t in re.split(r"\s[-–—]\s|[|:()\[\]\"“”«»]", original)}
        mejor, mejor_puntos = None, 0
        for i, nucleo, marcas_c, nombres in preparadas:
            if (" " + nucleo + " ") not in (" " + titulo_v + " ") or marcas_c != marcas_v:
                continue
            if not any((" " + n + " ") in (" " + titulo_v + " " + canal_v + " ") or
                       (len(n) >= 5 and n.replace(" ", "") in canal_v.replace(" ", "")) for n in nombres):
                continue
            exacto = nucleo in trozos
            if not exacto and " " not in nucleo:
                continue  # una sola palabra suelta dentro de otro título no es prueba suficiente
            puntos = len(nucleo) + (1000 if exacto else 0)
            if puntos > mejor_puntos:
                mejor, mejor_puntos = i, puntos
        if mejor is not None:
            resultado[mejor] = max(resultado.get(mejor, 0), int(video.get("vistas") or 0))
    return resultado


@app.post("/api/buscar/vistas")
def api_buscar_vistas():
    """Visualizaciones en YouTube de una lista de canciones. La página la llama por rondas: la primera usa
    una sola consulta para todo el artista y las siguientes buscan una a una las que falten."""
    cuerpo = request.get_json(silent=True) or {}
    artista = str(cuerpo.get("artista") or "").strip()[:200]
    # Al buscar canciones sueltas no hay un artista común: se consulta el texto buscado
    # y cada vídeo tiene que nombrar al artista de su propia canción.
    consulta = artista or str(cuerpo.get("consulta") or "").strip()[:200]
    lista = cuerpo.get("canciones")
    if not consulta or not isinstance(lista, list) or not lista or len(lista) > 120:
        return jsonify({"error": "Lista no válida."}), 400
    canciones = [{"titulo": str(c.get("titulo") or "")[:300], "artista": str(c.get("artista") or artista)[:300]}
                 if isinstance(c, dict) else {"titulo": "", "artista": artista} for c in lista]
    _poner_vistas_guardadas(canciones)
    faltan = [c for c in canciones if c["vistas"] is None and c["titulo"]]
    nuevas = []
    if faltan and not cuerpo.get("una_a_una"):
        for i, vistas in _repartir_vistas(_videos_mas_vistos_artista(consulta), faltan, artista).items():
            if vistas:
                faltan[i]["vistas"] = vistas
                nuevas.append(faltan[i])
    elif faltan:
        tanda = faltan[:16]

        def consultar(cancion):
            videos = _youtube_resultados(cancion["artista"] + " " + cancion["titulo"], timeout=6)
            return _repartir_vistas(videos, [cancion], artista).get(0, 0) if videos else None

        for cancion, vistas in zip(tanda, _en_paralelo(consultar, tanda, 9)):
            if vistas is not None:
                cancion["vistas"] = vistas
                nuevas.append(cancion)
    if nuevas:
        ahora = int(time.time())
        try:
            with _CANDADO_VISTAS_YOUTUBE:
                actuales = _ajuste_leer(_CLAVE_VISTAS_BUSCADOR, {})
                actuales = {k: v for k, v in (actuales if isinstance(actuales, dict) else {}).items()
                            if isinstance(v, list) and len(v) == 2 and ahora - float(v[1] or 0) < _DIAS_VISTAS_BUSCADOR * 86400}
                for cancion in nuevas:
                    actuales[_llave_voto(cancion["artista"], cancion["titulo"])] = [cancion["vistas"], ahora]
                if len(actuales) > 3000:
                    actuales = dict(sorted(actuales.items(), key=lambda kv: kv[1][1])[-3000:])
                _ajuste_escribir(_CLAVE_VISTAS_BUSCADOR, actuales)
        except Exception as error:
            app.logger.info("Buscar: no se pudieron guardar las visualizaciones: %s", type(error).__name__)
    return jsonify({"vistas": [c["vistas"] for c in canciones], "nuevas": len(nuevas)})


if __name__ == "__main__":
    print("Mi Radar Musical: http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)