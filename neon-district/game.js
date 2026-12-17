import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

window.__NEON_DISTRICT_READY = false;
window.__NEON_DISTRICT_MODEL_LOADED = false;
window.__NEON_DISTRICT_GAME_STARTED = false;

const $ = (id) => document.getElementById(id);
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const rand = (a, b) => a + Math.random() * (b - a);
const choose = (items) => items[Math.floor(Math.random() * items.length)];
const colorFrom = (hex) => new THREE.Color(hex);

const CAR_PRESETS = [
  { name: "PULSE GT", tagline: "BALANCED PULSE RACER", topSpeed: 72, accel: 23, steer: 1.05, color: "#08a8c7", handling: "BALANCED" },
  { name: "VORTEX", tagline: "AGILE PULSE SPEC", topSpeed: 68, accel: 25, steer: 1.35, color: "#f04452", handling: "AGILE" },
  { name: "TITAN", tagline: "HEAVY ARCADE RACER", topSpeed: 63, accel: 20, steer: 0.88, color: "#e8a13a", handling: "STABLE" },
  { name: "AERO", tagline: "ELECTRIC PULSE COUPE", topSpeed: 82, accel: 29, steer: 1.12, color: "#8c70ed", handling: "QUICK" }
];
const PAINTS = ["#08a8c7", "#f04452", "#e8a13a", "#8c70ed", "#e7edf0", "#31b978"];

const state = {
  started: false,
  paused: false,
  selectedCar: 0,
  selectedPaint: PAINTS[0],
  weather: "heavy",
  cameraMode: 0,
  tour: false,
  tourTime: 0,
  soundEnabled: true,
  keys: Object.create(null),
  touch: Object.create(null),
  yaw: 0,
  speed: 0,
  velocity: new THREE.Vector3(),
  pulseScore: 0,
  boostChain: 0,
  boostActive: false,
  boostEnergy: 100,
  shardsCollected: 0,
  nextLightningAt: 0,
  lightningUntil: 0,
  elapsed: 0,
  playTime: 0,
  lastHud: 0,
  fps: 60,
  fpsSamples: [],
  toastTimer: 0,
  audio: null
};

let scene, camera, renderer, clock;
let carGroup, carVisual, carModelTemplate = null;
let wheelNodes = [];
let rainPoints, rainPositions, rainVelocity, rainLinePositions;
let roadMaterial, waterMaterial, puddleGroup, puddleMaterial;
let pickupItems = [];
let pedestrians = [];
let stormLight = null;
let boostFxGroup = null;
let cityColliders = [];
let trafficCars = [];
let roadSegments = [];
let buildingsCount = 0;
let renderQuality = "AUTO";
let slowFrameSeconds = 0;
let lastStatsAt = 0;
let hudMinimap;
let audioNodes = null;
let brandName = new URLSearchParams(location.search).get("brand");
let brandAccent = new URLSearchParams(location.search).get("accent") || "#38e4ee";

const world = {
  width: 2400,
  half: 1200,
  mapScale: 0.0916,
  roadCoords: [-1080, -810, -540, -270, 0, 270, 540, 810, 1080],
  traffic: []
};

function setLoading(text) { $("loadingDetail").textContent = text; }
function toast(message, duration = 2300) {
  const el = $("toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => el.classList.remove("show"), duration);
}

function initRenderer() {
  const canvas = $("game");
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance", alpha: false });
  } catch (error) {
    $("fatalError").hidden = false;
    $("fatalError").textContent = "This browser could not create a WebGL graphics context. Try the latest Chrome or Firefox with hardware acceleration enabled.";
    throw error;
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.35));
  renderer.setSize(window.innerWidth, window.innerHeight, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.18;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  if(window.innerWidth<680 || new URLSearchParams(location.search).get("quality")==="low") applyRenderQuality("LOW");
  scene = new THREE.Scene();
  scene.background = new THREE.Color(0x071521);
  scene.fog = new THREE.FogExp2(0x071521, 0.00245);
  camera = new THREE.PerspectiveCamera(68, window.innerWidth / window.innerHeight, 0.1, 1400);
  camera.position.set(0, 7, -13);
  clock = new THREE.Clock();
  window.addEventListener("resize", onResize);
}

let worldPbr = null;

async function loadTextureSafe(filename, isColor = false) {
  const loader = new THREE.TextureLoader();
  const source = new URL("./assets/textures/" + filename, import.meta.url).href;
  try {
    const texture = await Promise.race([
      loader.loadAsync(source),
      new Promise(resolve => setTimeout(() => resolve(null), 12000))
    ]);
    if (!texture) {
      console.warn("Optional high-resolution asset timed out:", filename);
      return null;
    }
    texture.colorSpace = isColor ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    texture.wrapS = THREE.RepeatWrapping;
    texture.wrapT = THREE.RepeatWrapping;
    texture.anisotropy = Math.min(8, renderer?.capabilities?.getMaxAnisotropy?.() || 1);
    texture.needsUpdate = true;
    return texture;
  } catch (error) {
    console.warn("Optional high-resolution asset could not load:", filename, error);
    return null;
  }
}

async function loadPbrSet(asset, diffuseResolution, detailResolution = diffuseResolution, includeMetal = false) {
  const jobs = [
    loadTextureSafe(asset + "_diff_" + diffuseResolution + ".jpg", true),
    loadTextureSafe(asset + "_nor_gl_" + detailResolution + ".jpg"),
    loadTextureSafe(asset + "_rough_" + detailResolution + ".jpg"),
    includeMetal ? loadTextureSafe(asset + "_metal_" + detailResolution + ".jpg") : Promise.resolve(null)
  ];
  const [diffuse, normal, roughness, metalness] = await Promise.all(jobs);
  return { diffuse, normal, roughness, metalness };
}

async function loadWorldPbrAssets() {
  setLoading("Loading real photographic 2K and 4K materials…");
  const [asphalt, concreteFloor, concreteWall, metalPlate, nightCity] = await Promise.all([
    loadPbrSet("asphalt_02", "4k", "2k"),
    loadPbrSet("concrete_floor_02", "2k"),
    loadPbrSet("concrete_wall_001", "2k"),
    loadPbrSet("metal_plate_02", "2k", "2k", true),
    loadTextureSafe("modern_buildings_night_8k.jpg", true)
  ]);
  worldPbr = { asphalt, concreteFloor, concreteWall, metalPlate, nightCity };
  window.__NEON_DISTRICT_ASSETS_READY = true;
  window.__NEON_DISTRICT_ASSET_STATUS = {
    asphalt: Boolean(asphalt.diffuse && asphalt.normal),
    concreteFloor: Boolean(concreteFloor.diffuse),
    concreteWall: Boolean(concreteWall.diffuse),
    metalPlate: Boolean(metalPlate.diffuse),
    nightCityHDRI: Boolean(nightCity),
    resolutions: { asphalt: "4K", concreteFloor: "2K", concreteWall: "2K", metalPlate: "2K", nightCityHDRI: "8K" }
  };
}

function cloneRepeatedTexture(source, repeatX = 1, repeatY = 1) {
  if (!source) return null;
  const texture = source.clone();
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(Math.max(0.01, repeatX), Math.max(0.01, repeatY));
  texture.anisotropy = Math.min(8, renderer?.capabilities?.getMaxAnisotropy?.() || 1);
  texture.needsUpdate = true;
  return texture;
}

function applyPbrMaps(material, set, repeatX = 1, repeatY = 1) {
  if (!set) return material;
  if (set.diffuse) material.map = cloneRepeatedTexture(set.diffuse, repeatX, repeatY);
  if (set.normal) {
    material.normalMap = cloneRepeatedTexture(set.normal, repeatX, repeatY);
    material.normalScale?.set(0.62, 0.62);
  }
  if (set.roughness) material.roughnessMap = cloneRepeatedTexture(set.roughness, repeatX, repeatY);
  if (set.metalness) material.metalnessMap = cloneRepeatedTexture(set.metalness, repeatX, repeatY);
  material.needsUpdate = true;
  return material;
}

function makeRoadMaterial(width, depth) {
  const material = new THREE.MeshPhysicalMaterial({
    color: 0xffffff, roughness: 0.25, metalness: 0.28,
    clearcoat: 0.8, clearcoatRoughness: 0.12, envMapIntensity: 1.2
  });
  return applyPbrMaps(material, worldPbr?.asphalt, width / 6, depth / 6);
}

function applyRenderQuality(level) {
  if(!renderer)return;
  renderQuality=level;
  const low=level==="LOW";
  const dpr=window.devicePixelRatio||1;
  renderer.setPixelRatio(Math.min(dpr,low?0.9:1.35));
  renderer.shadowMap.enabled=!low;
  renderer.shadowMap.needsUpdate=true;
  renderer.setSize(window.innerWidth,window.innerHeight,false);
  if($("qualityValue"))$("qualityValue").textContent=low?"LOW":"AUTO";
}

function updateAdaptiveQuality(dt) {
  if(!renderer)return;
  if(state.fps<31)slowFrameSeconds+=dt;
  else slowFrameSeconds=Math.max(0,slowFrameSeconds-dt*1.8);
  if(slowFrameSeconds>3.2&&renderQuality!=="LOW"){
    applyRenderQuality("LOW");
    toast("GRAPHICS QUALITY REDUCED FOR SMOOTHER PLAY",2400);
  }
}

function updateTouchControlsVisibility() {
  const controls=$("touchControls");
  const pointerCoarse=window.matchMedia("(pointer:coarse)").matches;
  const show=window.innerWidth<720||pointerCoarse;
  if(state.started&&controls)controls.hidden=!show;
  window.__NEON_DISTRICT_TOUCH_STATE={
    started:state.started,
    width:window.innerWidth,
    pointerCoarse,
    shouldShow:show,
    hidden:controls?.hidden
  };
}

function onResize() {
  if (!renderer || !camera) return;
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, renderQuality==="LOW"?0.9:1.35));
  renderer.setSize(window.innerWidth, window.innerHeight, false);
  updateTouchControlsVisibility();
}

function mat(color, roughness = 0.7, metalness = 0, emissive = null, emissiveIntensity = 0) {
  return new THREE.MeshStandardMaterial({
    color, roughness, metalness,
    emissive: emissive || 0x000000,
    emissiveIntensity
  });
}

function addBox(parent, x, y, z, sx, sy, sz, material, cast = false, receive = false) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(sx, sy, sz), material);
  mesh.position.set(x, y, z);
  mesh.castShadow = cast;
  mesh.receiveShadow = receive;
  parent.add(mesh);
  return mesh;
}

function addCylinder(parent, x, y, z, radiusTop, radiusBottom, height, material, segments = 12, rotation = null) {
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radiusTop, radiusBottom, height, segments), material);
  mesh.position.set(x, y, z);
  if (rotation) mesh.rotation.set(rotation.x, rotation.y, rotation.z);
  mesh.castShadow = true;
  parent.add(mesh);
  return mesh;
}

function addPlane(parent, x, y, z, width, depth, material) {
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(width, depth), material);
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.set(x, y, z);
  mesh.receiveShadow = true;
  parent.add(mesh);
  return mesh;
}

function createNightEnvironment() {
  if (worldPbr?.nightCity) {
    worldPbr.nightCity.mapping = THREE.EquirectangularReflectionMapping;
    scene.background = worldPbr.nightCity;
    scene.environment = worldPbr.nightCity;
    scene.environmentIntensity = 0.86;
    return;
  }
  const canvas=document.createElement("canvas");
  canvas.width=1024;canvas.height=512;
  const ctx=canvas.getContext("2d");
  const gradient=ctx.createLinearGradient(0,0,0,512);
  gradient.addColorStop(0,"#030914");
  gradient.addColorStop(0.48,"#102538");
  gradient.addColorStop(0.72,"#07131e");
  gradient.addColorStop(1,"#020811");
  ctx.fillStyle=gradient;ctx.fillRect(0,0,1024,512);
  for(let i=0;i<90;i++){
    const x=i*12+rand(-7,7),w=rand(5,15),h=rand(12,86);
    ctx.fillStyle=choose(["#07121d","#0a1d2a","#102637"]);
    ctx.fillRect(x,350-h,w,h);
    for(let wy=350-h+5;wy<345;wy+=8){
      if(Math.random()<0.38)continue;
      ctx.fillStyle=choose(["rgba(55,220,241,.72)","rgba(235,65,139,.62)","rgba(255,184,91,.58)"]);
      ctx.fillRect(x+2,wy,2,3);
    }
  }
  const glow=(x,y,r,color)=>{
    const g=ctx.createRadialGradient(x,y,0,x,y,r);
    g.addColorStop(0,color);g.addColorStop(1,"rgba(0,0,0,0)");
    ctx.fillStyle=g;ctx.fillRect(x-r,y-r,r*2,r*2);
  };
  glow(190,255,170,"rgba(9,199,231,.50)");
  glow(720,285,180,"rgba(240,47,127,.42)");
  glow(490,220,130,"rgba(232,160,67,.28)");
  for(let i=0;i<120;i++){
    const x=rand(0,1024),y=rand(20,245),r=rand(1,3);
    ctx.fillStyle="rgba(180,221,235,.34)";ctx.fillRect(x,y,r,r);
  }
  const texture=new THREE.CanvasTexture(canvas);
  texture.mapping=THREE.EquirectangularReflectionMapping;
  texture.colorSpace=THREE.SRGBColorSpace;
  const pmrem=new THREE.PMREMGenerator(renderer);
  pmrem.compileEquirectangularShader();
  const target=pmrem.fromEquirectangular(texture);
  scene.environment=target.texture;
  scene.environmentIntensity=0.72;
  texture.dispose();pmrem.dispose();
}

function buildLighting() {
  createNightEnvironment();
  const ambient = new THREE.HemisphereLight(0x638fa9, 0x07121b, 1.25);
  scene.add(ambient);
  const moon = new THREE.DirectionalLight(0x8bb9d9, 1.45);
  moon.position.set(-220, 280, -180);
  moon.castShadow = true;
  moon.shadow.mapSize.set(1024, 1024);
  moon.shadow.camera.left = -220;
  moon.shadow.camera.right = 220;
  moon.shadow.camera.top = 220;
  moon.shadow.camera.bottom = -220;
  scene.add(moon);

  const cyan = new THREE.PointLight(0x00b9d8, 680, 240, 2);
  cyan.position.set(-170, 42, -90);
  scene.add(cyan);
  const pink = new THREE.PointLight(0xf32d78, 520, 210, 2);
  pink.position.set(180, 35, -130);
  scene.add(pink);
  const amber = new THREE.PointLight(0xffa640, 430, 180, 2);
  amber.position.set(40, 22, 330);
  scene.add(amber);
  stormLight=new THREE.DirectionalLight(0x9fdcff,0);
  stormLight.position.set(80,160,-40);
  scene.add(stormLight);
}

function buildGround() {
  const groundMat = applyPbrMaps(mat(0xffffff, 0.94, 0.05), worldPbr?.concreteFloor, 420, 420);
  addPlane(scene, 0, -0.2, 0, 2520, 2520, groundMat);
  for (const c of world.roadCoords) {
    addPlane(scene, c, 0.015, 0, 17, 2520, makeRoadMaterial(17, 2520));
    addPlane(scene, 0, 0.015, c, 2520, 17, makeRoadMaterial(2520, 17));
    roadSegments.push({ x: c, z: 0, vertical: true }, { x: 0, z: c, vertical: false });
  }
  roadMaterial = makeRoadMaterial(260, 18);
  const lineMat = new THREE.MeshStandardMaterial({ color: 0x91a6ad, roughness: 0.65, emissive: 0x283942, emissiveIntensity: 0.16 });
  const dashGeo = new THREE.BoxGeometry(4.4, 0.035, 0.16);
  const dashCount = world.roadCoords.length * 2 * 60;
  const dashes = new THREE.InstancedMesh(dashGeo, lineMat, dashCount);
  let index = 0;
  const obj = new THREE.Object3D();
  for (const c of world.roadCoords) {
    for (let p = -1200; p <= 1200; p += 55) {
      obj.position.set(p, 0.065, c); obj.rotation.set(0, 0, 0); obj.scale.set(1, 1, 1); obj.updateMatrix(); dashes.setMatrixAt(index++, obj.matrix);
      obj.position.set(c, 0.065, p); obj.rotation.y = Math.PI / 2; obj.updateMatrix(); dashes.setMatrixAt(index++, obj.matrix);
    }
  }
  dashes.count = index;
  scene.add(dashes);
  // Narrow edge lines make the wide avenues readable at speed.
  const edgeMat = mat(0x2f5967, 0.5, 0.2, 0x062d3b, 0.8);
  for (const c of world.roadCoords) {
    for (const side of [-1, 1]) {
      addBox(scene, 0, 0.06, c + side * 8.1, 2520, 0.035, 0.10, edgeMat);
      addBox(scene, c + side * 8.1, 0.06, 0, 0.10, 0.035, 2520, edgeMat);
    }
  }
  createRoadPuddles();
  // Crosswalk stripes are instanced for a low draw-call budget.
  const crossMat = mat(0xb3c4c9, 0.7, 0, 0x122d36, 0.1);
  const crossGeo = new THREE.BoxGeometry(1.1,0.035,5.4);
  const crossCount = 5*5*6*2;
  const crosswalks = new THREE.InstancedMesh(crossGeo,crossMat,crossCount);
  const crossTemp = new THREE.Object3D();
  let crossIndex=0;
  for (const cx of [-540, -270, 0, 270, 540]) {
    for (const cz of [-540, -270, 0, 270, 540]) {
      for (let stripe = 0; stripe < 6; stripe++) {
        for (const side of [-1,1]) {
          crossTemp.position.set(cx-7+stripe*2.2,0.075,cz+side*10);
          crossTemp.rotation.set(0,0,0);crossTemp.scale.set(1,1,1);crossTemp.updateMatrix();
          crosswalks.setMatrixAt(crossIndex++,crossTemp.matrix);
        }
      }
    }
  }
  crosswalks.count=crossIndex;
  crosswalks.instanceMatrix.needsUpdate=true;
  scene.add(crosswalks);
}

function createRoadPuddles() {
  puddleMaterial=new THREE.MeshPhysicalMaterial({
    color:0x142f40,roughness:0.045,metalness:0.68,clearcoat:1,
    clearcoatRoughness:0.015,envMapIntensity:1.65,
    transparent:true,opacity:0.43,depthWrite:false
  });
  const count=115;
  const geometry=new THREE.CircleGeometry(1,20);
  puddleGroup=new THREE.InstancedMesh(geometry,puddleMaterial,count);
  const temp=new THREE.Object3D();
  for(let i=0;i<count;i++){
    const road=choose(world.roadCoords);
    const along=rand(-1110,1110);
    const vertical=Math.random()>0.5;
    temp.position.set(
      vertical?road+choose([-5.1,5.1])+rand(-1.2,1.2):along,
      0.038,
      vertical?along:road+choose([-5.1,5.1])+rand(-1.2,1.2)
    );
    temp.rotation.set(-Math.PI/2,rand(-0.35,0.35),0);
    temp.scale.set(rand(1.2,4.7),rand(0.55,1.9),1);
    temp.updateMatrix();
    puddleGroup.setMatrixAt(i,temp.matrix);
  }
  puddleGroup.instanceMatrix.needsUpdate=true;
  scene.add(puddleGroup);
}

function buildCityBlocks() {
  setLoading("Generating towers, storefronts and street grids…");
  const buildings = [];
  const windows = [];
  const windowsSide = [];
  const palette = [0x142a3a, 0x1b2d3b, 0x172232, 0x203746, 0x172b36, 0x25293b];
  for (let gx = -945; gx <= 945; gx += 270) {
    for (let gz = -945; gz <= 945; gz += 270) {
      const district = districtAt(gx, gz);
      const count = district === "NEON CORE" ? 5 : district === "INDUSTRIAL HARBOR" ? 4 : 4;
      for (let n = 0; n < count; n++) {
        const width = district === "NEON CORE" ? rand(22, 42) : rand(22, 38);
        const depth = district === "INDUSTRIAL HARBOR" ? rand(26, 44) : rand(22, 40);
        const x = gx + rand(-82, 82);
        const z = gz + rand(-82, 82);
        let h;
        if (district === "NEON CORE") h = rand(38, 96);
        else if (district === "INDUSTRIAL HARBOR") h = rand(12, 26);
        else h = rand(15, 38);
        if (Math.abs(x) < 80 && Math.abs(z) < 80) h += rand(10, 24);
        buildings.push({ x, z, w: width, d: depth, h, color: choose(palette), district });
      }
    }
  }
  // A signature skyline cluster.
  for (let i = 0; i < 18; i++) {
    buildings.push({ x: rand(-740, -180), z: rand(-650, -180), w: rand(25, 36), d: rand(25, 35), h: rand(70, 118), color: choose(palette), district: "NEON CORE" });
  }
  cityColliders = buildings.map(b => ({ x: b.x, z: b.z, w: b.w, d: b.d, h: b.h }));

  const boxGeo = new THREE.BoxGeometry(1, 1, 1);
  const buildingMaterial = applyPbrMaps(
    new THREE.MeshStandardMaterial({ color: 0xffffff, vertexColors: true, roughness: 0.72, metalness: 0.16 }),
    worldPbr?.concreteWall, 3.2, 5.5
  );
  const instancedBuildings = new THREE.InstancedMesh(boxGeo, buildingMaterial, buildings.length);
  instancedBuildings.castShadow = true;
  instancedBuildings.receiveShadow = true;
  const temp = new THREE.Object3D();
  const tempColor = new THREE.Color();
  buildings.forEach((b, i) => {
    temp.position.set(b.x, b.h / 2, b.z);
    temp.scale.set(b.w, b.h, b.d);
    temp.updateMatrix();
    instancedBuildings.setMatrixAt(i, temp.matrix);
    tempColor.setHex(b.color);
    instancedBuildings.setColorAt(i, tempColor);
    if (b.district === "NEON CORE" && b.h > 65) {
      addBox(scene, b.x, b.h + 1, b.z, b.w * 0.65, 1, b.d * 0.65, mat(0x234353, 0.4, 0.7, 0x073d4d, 0.9));
    }
  });
  instancedBuildings.instanceMatrix.needsUpdate = true;
  scene.add(instancedBuildings);

  const windowGeo = new THREE.BoxGeometry(1.2, 1.0, 0.07);
  const sideWindowGeo = new THREE.BoxGeometry(0.07, 1.0, 1.2);
  const windowMat = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0x4ddbed, emissiveIntensity: 1.6, roughness: 0.22, metalness: 0.1 });
  const windowSideMat = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xf05a94, emissiveIntensity: 1.3, roughness: 0.22 });
  for (const b of buildings) {
    const floors = Math.floor(b.h / 4.0);
    const cols = Math.max(3, Math.floor(b.w / 5.2));
    for (let f = 1; f < floors; f++) {
      for (let col = 0; col < cols; col++) {
        if (Math.random() > 0.2) {
          const wx = b.x - b.w / 2 + 3 + col * ((b.w - 6) / Math.max(1, cols - 1));
          const wy = f * 3.6;
          windows.push([wx, wy, b.z - b.d / 2 - 0.05]);
          windows.push([wx, wy, b.z + b.d / 2 + 0.05]);
        }
      }
      const sideCols = Math.max(2, Math.floor(b.d / 6));
      for (let col = 0; col < sideCols; col++) {
        if (Math.random() > 0.33) {
          const wz = b.z - b.d / 2 + 3 + col * ((b.d - 6) / Math.max(1, sideCols - 1));
          const wy = f * 3.6;
          windowsSide.push([b.x - b.w / 2 - 0.05, wy, wz]);
          windowsSide.push([b.x + b.w / 2 + 0.05, wy, wz]);
        }
      }
    }
  }
  function buildWindowInstanced(geo, material, list) {
    if (!list.length) return;
    const inst = new THREE.InstancedMesh(geo, material, list.length);
    const o = new THREE.Object3D();
    list.forEach((p, i) => { o.position.set(p[0], p[1], p[2]); o.updateMatrix(); inst.setMatrixAt(i, o.matrix); });
    inst.instanceMatrix.needsUpdate = true;
    scene.add(inst);
  }
  buildWindowInstanced(windowGeo, windowMat, windows);
  buildWindowInstanced(sideWindowGeo, windowSideMat, windowsSide);
  buildingsCount = buildings.length;

  // Rooftop signs, each made from a canvas texture so every sign has its own name.
  const signNames = ["NOVA", "SYNTH", "KAIRO", "VANTA", "ORBIT", "LUMA", "NEXUS", "VOLT"];
  const neonColors = ["#2ce7f0", "#ff4e93", "#ffbf59", "#9d83ff"];
  for (let i = 0; i < 18; i++) {
    const b = choose(buildings.filter(v => v.district === "NEON CORE" && v.h > 30));
    if (!b) continue;
    const texture = makeSignTexture(choose(signNames), choose(neonColors));
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(7.2, 2.0), new THREE.MeshBasicMaterial({ map: texture, transparent: true, side: THREE.DoubleSide }));
    sign.position.set(b.x, Math.min(b.h - 4, 42), b.z + b.d / 2 + 0.2);
    scene.add(sign);
  }
  createBillboard();
}

function makeSignTexture(text, glow) {
  const c = document.createElement("canvas"); c.width = 512; c.height = 128;
  const ctx = c.getContext("2d");
  ctx.fillStyle = "rgba(2,12,20,.90)"; ctx.fillRect(0,0,c.width,c.height);
  ctx.strokeStyle = glow; ctx.lineWidth = 5; ctx.strokeRect(5,5,502,118);
  ctx.shadowColor = glow; ctx.shadowBlur = 24;
  ctx.fillStyle = "#ffffff"; ctx.font = "900 62px Arial"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(text,256,66);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; return tex;
}

function createBillboard() {
  if (!brandName) return;
  const title = brandName.replace(/[<>]/g, "").slice(0, 30).toUpperCase();
  const texture = makeSignTexture(title, brandAccent);
  const board = new THREE.Mesh(new THREE.PlaneGeometry(18, 4.5), new THREE.MeshBasicMaterial({ map: texture, side: THREE.DoubleSide }));
  board.position.set(-90, 31, -180);
  board.rotation.y = Math.PI * 0.15;
  scene.add(board);
  const glow = new THREE.PointLight(0x35dce6, 200, 60);
  glow.position.set(-90, 32, -165);
  scene.add(glow);
}

function buildPulsePickups() {
  pickupItems=[];
  const points=[
    [-810,-810],[-540,0],[-270,540],[0,-540],[270,810],[540,-270],
    [810,270],[-1080,810],[1080,-810],[-810,270],[0,810],[540,540]
  ];
  const shardMaterial=new THREE.MeshStandardMaterial({
    color:0x9dfbff,emissive:0x16cce8,emissiveIntensity:2.4,
    metalness:0.5,roughness:0.18
  });
  const ringMaterial=new THREE.MeshBasicMaterial({
    color:0x2de4f0,transparent:true,opacity:0.82,
    blending:THREE.AdditiveBlending,depthWrite:false
  });
  for(let i=0;i<points.length;i++){
    const group=new THREE.Group();
    const shard=new THREE.Mesh(new THREE.IcosahedronGeometry(1.05,1),shardMaterial);
    shard.scale.set(0.75,1.1,0.75);
    const ring=new THREE.Mesh(new THREE.TorusGeometry(1.45,0.055,8,28),ringMaterial);
    ring.rotation.x=Math.PI/2.4;
    group.add(shard,ring);
    group.position.set(points[i][0],2.5,points[i][1]);
    scene.add(group);
    pickupItems.push({group,ring,shard,baseY:2.5,phase:rand(0,Math.PI*2),active:true,respawnAt:0});
  }
}

function updatePulsePickups(dt) {
  if(!carGroup)return;
  for(const item of pickupItems){
    if(item.active){
      item.group.rotation.y+=dt*0.85;
      item.ring.rotation.z+=dt*0.6;
      item.group.position.y=item.baseY+Math.sin(state.elapsed*2.3+item.phase)*0.22;
      const dx=carGroup.position.x-item.group.position.x;
      const dz=carGroup.position.z-item.group.position.z;
      if(dx*dx+dz*dz<30){
        item.active=false;
        item.group.visible=false;
        item.respawnAt=state.elapsed+26;
        state.shardsCollected++;
        state.pulseScore+=250;
        state.boostEnergy=Math.min(100,state.boostEnergy+24);
        updatePulseHud();
        playArcadeChime();
        toast("PULSE SHARD +250 · BOOST RECHARGED",1500);
      }
    }else if(state.elapsed>=item.respawnAt){
      item.active=true;
      item.group.visible=true;
    }
  }
}

function createCityWalkways() {
  const pavement=applyPbrMaps(mat(0xffffff,.91,.06),worldPbr?.concreteFloor,1.4,140);
  const curb=applyPbrMaps(mat(0x788a90,.76,.12),worldPbr?.concreteFloor,1,1);
  for(const road of world.roadCoords){
    for(const side of [-1,1]){
      const offset=side*11.65;
      addPlane(scene,road+offset,0.025,0,4.8,2520,pavement);
      addPlane(scene,0,0.025,road+offset,2520,4.8,pavement);
      addBox(scene,road+side*8.95,0.11,0,0.18,0.20,2520,curb);
      addBox(scene,0,0.11,road+side*8.95,2520,0.20,0.18,curb);
    }
  }
  const postMat=mat(0x344c59,.38,.72,0x082b3b,.45);
  const capMat=mat(0x8feefa,.2,.3,0x2dd7e9,2.0);
  const postGeo=new THREE.CylinderGeometry(.075,.095,.82,8);
  const capGeo=new THREE.CylinderGeometry(.085,.085,.12,8);
  const positions=[];
  for(const road of world.roadCoords){
    for(const side of [-1,1]){
      for(let along=-1000;along<=1000;along+=250){
        if(Math.abs(along%270)<42)continue;
        positions.push([road+side*14.4,along],[along,road+side*14.4]);
      }
    }
  }
  const posts=new THREE.InstancedMesh(postGeo,postMat,positions.length);
  const caps=new THREE.InstancedMesh(capGeo,capMat,positions.length);
  const temp=new THREE.Object3D();
  positions.forEach(([x,z],i)=>{
    temp.position.set(x,.43,z);temp.rotation.set(0,0,0);temp.updateMatrix();posts.setMatrixAt(i,temp.matrix);
    temp.position.set(x,.87,z);temp.updateMatrix();caps.setMatrixAt(i,temp.matrix);
  });
  posts.instanceMatrix.needsUpdate=true;caps.instanceMatrix.needsUpdate=true;
  scene.add(posts,caps);
}

function createStreetShelters() {
  const frame=applyPbrMaps(mat(0xffffff,.35,.78),worldPbr?.metalPlate,2.5,2.5);
  const glass=new THREE.MeshPhysicalMaterial({color:0x75cbdc,roughness:.12,metalness:.22,transparent:true,opacity:.22,clearcoat:1});
  const seat=mat(0x263b48,.56,.42);
  const roof=applyPbrMaps(mat(0xffffff,.3,.65,0x063446,.18),worldPbr?.metalPlate,3.5,2.5);
  const stops=[[-810,-120],[-270,-390],[270,660],[810,-660],[-540,810],[540,120]];
  for(const [x,z] of stops){
    const g=new THREE.Group();
    addBox(g,0,.12,0,5.8,.24,2.0,frame);
    addBox(g,0,2.65,-.88,5.9,.16,2.05,roof);
    for(const side of [-1,1]){
      addBox(g,side*2.72,1.35,-.88,.12,2.55,.12,frame);
      addBox(g,side*2.72,1.35,.08,.12,2.55,.12,frame);
    }
    addBox(g,0,1.38,-.86,5.35,2.28,.035,glass);
    addBox(g,0,.62,.48,2.7,.14,.55,seat);
    addBox(g,0,.38,.48,2.7,.16,.55,frame);
    const signTex=makeSignTexture("NIGHT LINE","#39dce9");
    const sign=new THREE.Mesh(new THREE.PlaneGeometry(1.8,.48),new THREE.MeshBasicMaterial({map:signTex,side:THREE.DoubleSide}));
    sign.position.set(0,2.22,-.78);g.add(sign);
    g.position.set(x+12.7,0,z);
    g.rotation.y=Math.PI/2;
    scene.add(g);
  }
}

function createPedestrians() {
  pedestrians=[];
  const outfits=[0x21c0c9,0xe34e89,0xe9aa42,0x78b88a,0x9b83e8,0xe7e9ef,0x397fba,0xd56b48];
  const skinTones=[0x8e654e,0xb47c5a,0x704c3c,0xd0a17f,0x9d7155,0xc18a69,0x77523e,0xb98568];
  const placements=[
    {x:-258.35,z:-180,axis:"z",min:-235,max:-85,dir:1},
    {x:11.65,z:-330,axis:"z",min:-410,max:-210,dir:-1},
    {x:258.35,z:720,axis:"z",min:620,max:840,dir:1},
    {x:-258.35,z:770,axis:"z",min:660,max:900,dir:-1},
    {x:822.7,z:-500,axis:"z",min:-720,max:-300,dir:1},
    {x:528.35,z:340,axis:"z",min:240,max:480,dir:-1},
    {x:-180,z:11.65,axis:"x",min:-240,max:-90,dir:1},
    {x:640,z:-258.35,axis:"x",min:520,max:760,dir:-1}
  ];
  const visorMat=mat(0x9dfbff,.22,.18,0x43dcec,1.8);
  placements.forEach((p,index)=>{
    const root=new THREE.Group();
    const jacket=mat(outfits[index],.72,.04);
    const trousers=mat([0x182839,0x29364b,0x283033,0x343044][index%4],.86,.02);
    const skin=mat(skinTones[index],.78,.0);
    const shoes=mat(0x111820,.72,.08);
    const torso=new THREE.Mesh(new THREE.CapsuleGeometry(.23,.58,3,8),jacket);
    torso.position.y=1.18;root.add(torso);
    const head=new THREE.Mesh(new THREE.SphereGeometry(.19,12,9),skin);
    head.position.y=1.78;root.add(head);
    const visor=new THREE.Mesh(new THREE.BoxGeometry(.29,.055,.035),visorMat);
    visor.position.set(0,1.80,.165);root.add(visor);
    const backpack=new THREE.Mesh(new THREE.BoxGeometry(.32,.38,.18),darkenMaterial(jacket));
    backpack.position.set(0,1.21,-.235);root.add(backpack);
    const arms=[],legs=[];
    for(const side of [-1,1]){
      const arm=new THREE.Group();
      arm.position.set(side*.25,1.43,0);
      const armMesh=new THREE.Mesh(new THREE.CapsuleGeometry(.095,.39,3,7),jacket);
      armMesh.position.y=-.25;arm.add(armMesh);root.add(arm);arms.push(arm);
      const leg=new THREE.Group();
      leg.position.set(side*.12,.60,0);
      const legMesh=new THREE.Mesh(new THREE.CapsuleGeometry(.115,.42,3,7),trousers);
      legMesh.position.y=-.27;leg.add(legMesh);
      const shoe=new THREE.Mesh(new THREE.BoxGeometry(.19,.11,.30),shoes);
      shoe.position.set(0,-.53,.06);leg.add(shoe);root.add(leg);legs.push(leg);
    }
    const badge=new THREE.Mesh(new THREE.BoxGeometry(.12,.18,.025),visorMat);
    badge.position.set(.13,1.28,.21);root.add(badge);
    root.position.set(p.x,0,p.z);
    root.rotation.y=p.axis==="z"?(p.dir>0?0:Math.PI):(p.dir>0?Math.PI/2:-Math.PI/2);
    scene.add(root);
    pedestrians.push({root,arms,legs,axis:p.axis,min:p.min,max:p.max,dir:p.dir,speed:rand(1.1,1.8),phase:rand(0,Math.PI*2),baseX:p.x,baseZ:p.z});
  });
}

function darkenMaterial(source) {
  const clone=source.clone();
  clone.color.multiplyScalar(.58);
  clone.roughness=.88;
  return clone;
}

function updatePedestrians(dt) {
  for(const person of pedestrians){
    person.phase+=dt*person.speed*4.6;
    const stride=Math.sin(person.phase);
    person.legs[0].rotation.x=stride*.42;
    person.legs[1].rotation.x=-stride*.42;
    person.arms[0].rotation.x=-stride*.30;
    person.arms[1].rotation.x=stride*.30;
    person.root.position.y=.035+Math.abs(stride)*.025;
    if(person.axis==="z"){
      person.root.position.z+=person.dir*person.speed*dt;
      if(person.root.position.z>person.max)person.root.position.z=person.min;
      if(person.root.position.z<person.min)person.root.position.z=person.max;
    }else{
      person.root.position.x+=person.dir*person.speed*dt;
      if(person.root.position.x>person.max)person.root.position.x=person.min;
      if(person.root.position.x<person.min)person.root.position.x=person.max;
    }
  }
}

function createTreesAndStreetFurniture() {
  const trunkMat = mat(0x473d34, 0.9);
  const leavesMat = mat(0x0b514f, 0.7, 0.0, 0x032b31, 0.25);
  const trunk = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.24, 0.34, 3.0, 7), trunkMat, 120);
  const leaves = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 9, 7), leavesMat, 120);
  const o = new THREE.Object3D();
  let index = 0;
  for (let x = -1120; x <= 1120; x += 115) {
    for (let z = -1120; z <= 1120; z += 115) {
      if (Math.random() > 0.47) continue;
      if (Math.abs(x % 270) < 58 || Math.abs(z % 270) < 58) continue;
      const tx = x + rand(-18,18), tz = z + rand(-18,18);
      if (tx > 920 && Math.abs(tz) < 390) continue;
      o.position.set(tx, 1.5, tz); o.scale.set(1,1,1); o.updateMatrix(); trunk.setMatrixAt(index,o.matrix);
      o.position.set(tx,4.3,tz); o.scale.set(rand(2.0,3.4),rand(2.4,3.6),rand(2.0,3.4)); o.updateMatrix(); leaves.setMatrixAt(index,o.matrix);
      index++;
      if (index >= 120) break;
    }
    if (index >= 120) break;
  }
  trunk.count = index; leaves.count = index;
  trunk.instanceMatrix.needsUpdate = true; leaves.instanceMatrix.needsUpdate = true;
  scene.add(trunk, leaves);

  const poleMat = mat(0x374d58,0.35,0.68);
  const lampMat = new THREE.MeshStandardMaterial({ color:0xa5f7ff, emissive:0x37dff1, emissiveIntensity:2.5, roughness:0.2 });
  const poles = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.09,0.13,7,8),poleMat,100);
  const heads = new THREE.InstancedMesh(new THREE.BoxGeometry(1.25,0.16,0.45),lampMat,100);
  let p=0;
  for (const c of world.roadCoords) {
    for (let s=-1;s<=1;s+=2) {
      for (let n=-1080;n<=1080;n+=270) {
        if (p>=100) break;
        const x = c + s*11.5, z = n;
        o.position.set(x,3.5,z); o.scale.set(1,1,1); o.updateMatrix(); poles.setMatrixAt(p,o.matrix);
        o.position.set(x + s*0.7,7.05,z); o.scale.set(1,1,1); o.updateMatrix(); heads.setMatrixAt(p,o.matrix);
        p++;
      }
    }
  }
  poles.count=p; heads.count=p; poles.instanceMatrix.needsUpdate=true; heads.instanceMatrix.needsUpdate=true;
  scene.add(poles,heads);
  for (let i=0;i<16;i++) {
    const glow = new THREE.PointLight(0x36cce5, 32, 24, 2);
    const x = rand(-420,420), z = rand(-420,420);
    glow.position.set(x,6.8,z); scene.add(glow);
  }
}

function createHarborAndHills() {
  const waterMat = new THREE.MeshStandardMaterial({ color:0x061f31, roughness:0.12, metalness:0.72, emissive:0x021b29, emissiveIntensity:0.38 });
  waterMaterial = waterMat;
  addPlane(scene, 1165, -0.07, 0, 260, 2480, waterMat);
  const dockMat = mat(0x343d45,0.8,0.2);
  for (let z=-940;z<=940;z+=235) {
    addBox(scene,1040,0.25,z,22,0.5,105,dockMat,true);
    for (const side of [-1,1]) addCylinder(scene,1040,-1.2,z+side*42,0.7,0.7,3,mat(0x31414a,0.85),8);
  }
  // Instanced freight containers and ribs keep the harbor detailed with low draw calls.
  const containerCount=8*28;
  const containerGeo=new THREE.BoxGeometry(1,1,1);
  const containerMat=applyPbrMaps(
    new THREE.MeshStandardMaterial({color:0xffffff,roughness:.58,metalness:.48}),
    worldPbr?.metalPlate, 3.5, 1.8
  );
  const containerBodies=new THREE.InstancedMesh(containerGeo,containerMat,containerCount);
  containerBodies.castShadow=true;containerBodies.receiveShadow=true;
  const ribCount=containerCount*5;
  const ribGeo=new THREE.BoxGeometry(.09,1,.08);
  const ribMat=mat(0x9eabb0,.6,.45);
  const containerRibs=new THREE.InstancedMesh(ribGeo,ribMat,ribCount);
  const containerPalette=[0x983f4d,0x1b6b7e,0xb17a37,0x355b66];
  const tempContainer=new THREE.Object3D();
  let bodyIndex=0,ribIndex=0;
  for(let x=650;x<1000;x+=48) {
    for(let z=-820;z<820;z+=60) {
      const h=rand(2.5,4.4);
      tempContainer.position.set(x,h/2,z);
      tempContainer.scale.set(38,h,24);
      tempContainer.rotation.set(0,0,0);
      tempContainer.updateMatrix();
      containerBodies.setMatrixAt(bodyIndex,tempContainer.matrix);
      containerBodies.setColorAt(bodyIndex,new THREE.Color(choose(containerPalette)));
      cityColliders.push({x,z,w:38,d:24,h});
      bodyIndex++;
      for(let k=0;k<5;k++) {
        tempContainer.position.set(x-15+k*7.5,h/2,z+12.08);
        tempContainer.scale.set(1,h*.78,1);
        tempContainer.updateMatrix();
        containerRibs.setMatrixAt(ribIndex++,tempContainer.matrix);
      }
    }
  }
  containerBodies.instanceMatrix.needsUpdate=true;
  containerBodies.instanceColor.needsUpdate=true;
  containerRibs.count=ribIndex;
  containerRibs.instanceMatrix.needsUpdate=true;
  scene.add(containerBodies,containerRibs);
  // East-west bridge links the city to the far harbor bank.
  addPlane(scene, 1165, 4.6, 0, 260, 18, roadMaterial);
  const railMat = mat(0x536a76,0.32,0.7);
  addBox(scene,1165,6.0,-9.2,260,1.7,0.45,railMat);
  addBox(scene,1165,6.0,9.2,260,1.7,0.45,railMat);
  for(let x=1080;x<=1260;x+=45) addBox(scene,x,1.7,0,2.2,3.4,18,mat(0x223e4b,0.75,0.25));
  // Waterfall on the northern edge of the harbor, framed by rock walls.
  const waterfall = new THREE.Mesh(new THREE.PlaneGeometry(190,54),new THREE.MeshStandardMaterial({color:0x1c829d,emissive:0x07536d,emissiveIntensity:0.8,roughness:0.12,metalness:0.35,transparent:true,opacity:0.88,side:THREE.DoubleSide}));
  waterfall.position.set(1165,24,-1080);
  waterfall.rotation.y=Math.PI/2;
  scene.add(waterfall);
  const rockMat=mat(0x252e37,0.95);
  addBox(scene,1270,24,-1080,18,48,205,rockMat,true);
  addBox(scene,1060,24,-1080,18,48,205,rockMat,true);
  // Raised old-heights terrain mounds and retaining walls.
  const hillMat = mat(0x142d31,0.96,0.02);
  for(let i=0;i<24;i++){
    const hill=new THREE.Mesh(new THREE.SphereGeometry(rand(42,78),14,9),hillMat);
    hill.position.set(rand(-900,900),-9,rand(560,1060));
    hill.scale.y=rand(0.35,0.72); hill.castShadow=true; scene.add(hill);
  }
}

function districtAt(x,z) {
  if (z > 420 && x > -1050 && x < 1050) return "OLD HEIGHTS";
  if (x > 240 && z < 420) return "INDUSTRIAL HARBOR";
  return "NEON CORE";
}

function createTrafficCar(index) {
  const group = new THREE.Group();
  const color = choose([0xe6edf0,0x9a354d,0x237d9c,0xb58846,0x4b5364,0x2d9d7a]);
  const bodyMat = mat(color,0.32,0.55);
  const glassMat = mat(0x092333,0.12,0.25);
  const lampMat = mat(0xffe8b3,0.18,0.0,0xffa33d,1.8);
  const tireMat = mat(0x070b0f,0.9);
  addBox(group,0,0.65,0,1.75,0.85,3.65,bodyMat,true);
  addBox(group,0,1.25,-0.18,1.38,0.55,1.72,glassMat);
  for(const x of [-0.68,0.68]) {
    for(const z of [-1.2,1.2]) {
      const wheel=new THREE.Mesh(new THREE.CylinderGeometry(0.34,0.34,0.18,12),tireMat);
      wheel.rotation.z=Math.PI/2; wheel.position.set(x,0.4,z); group.add(wheel);
    }
    addBox(group,x*0.7,0.72,1.83,0.32,0.12,0.05,lampMat);
  }
  const vertical = index%2===0;
  const lane = index%4<2 ? -3.2 : 3.2;
  const road = world.roadCoords[(index*2+2)%world.roadCoords.length];
  const speed = rand(9,18)*(index%3===0?1:-1);
  if(vertical) group.position.set(road+lane,0,rand(-1160,1160));
  else group.position.set(rand(-1160,1160),0,road+lane);
  // Keep the spawn intersection clear so the player can leave the garage freely.
  if(Math.hypot(group.position.x,group.position.z)<125){
    if(vertical)group.position.z=choose([-260,260]);
    else group.position.x=choose([-260,260]);
  }
  group.rotation.y=vertical? (speed>0?0:Math.PI):(speed>0?Math.PI/2:-Math.PI/2);
  scene.add(group);
  trafficCars.push({group,vertical,lane,road,speed,index});
}

function createPlayerCar() {
  carGroup = new THREE.Group();
  carGroup.position.set(0,0.02,0);
  scene.add(carGroup);
  buildFallbackCar();
  const loader = new GLTFLoader();
  loader.load(new URL("./assets/PULSE_GT.glb", import.meta.url).href, (gltf) => {
    carModelTemplate = gltf.scene;
    window.__NEON_DISTRICT_MODEL_LOADED = true;
    rebuildPlayerCar();
    setLoading("PULSE GT loaded — finishing city lighting…");
  }, undefined, (error) => {
    window.__NEON_DISTRICT_MODEL_LOADED = false;
    window.__NEON_DISTRICT_MODEL_ERROR = String(error);
    console.warn("PULSE GT GLB not loaded; using procedural fallback car.", error);
  });
}

function attachCarEffects() {
  boostFxGroup=new THREE.Group();
  boostFxGroup.visible=false;
  const plumeMat=new THREE.MeshBasicMaterial({
    color:0x25d9f4,transparent:true,opacity:0.56,
    blending:THREE.AdditiveBlending,depthWrite:false
  });
  const coreMat=new THREE.MeshBasicMaterial({
    color:0xb6fbff,transparent:true,opacity:0.75,
    blending:THREE.AdditiveBlending,depthWrite:false
  });
  for(const x of [-0.48,0.48]){
    const plume=new THREE.Mesh(new THREE.ConeGeometry(0.22,3.25,12),plumeMat);
    plume.rotation.x=-Math.PI/2;
    plume.position.set(x,0.62,-3.12);
    boostFxGroup.add(plume);
    const core=new THREE.Mesh(new THREE.ConeGeometry(0.085,2.2,10),coreMat);
    core.rotation.x=-Math.PI/2;
    core.position.set(x,0.62,-3.48);
    boostFxGroup.add(core);
  }
  carGroup.add(boostFxGroup);
  const target=new THREE.Object3D();
  target.position.set(0,0.25,42);
  carGroup.add(target);
  for(const x of [-0.58,0.58]){
    const headlight=new THREE.SpotLight(0xbcefff,115,90,0.42,0.55,1.35);
    headlight.position.set(x,0.82,2.02);
    headlight.target=target;
    headlight.castShadow=false;
    carGroup.add(headlight);
  }
  const rearGlow=new THREE.PointLight(0xf52b54,13,8,2);
  rearGlow.position.set(0,0.58,-2.15);
  carGroup.add(rearGlow);
}

function buildFallbackCar() {
  const root=new THREE.Group();
  const body=mat(state.selectedPaint,0.22,0.78);
  const glass=mat(0x0a3344,0.13,0.35);
  const dark=mat(0x0a1119,0.45,0.4);
  const metal=mat(0xa8b8bd,0.22,0.85);
  const light=mat(0xe9fbff,0.12,0.1,0xc3f5ff,3.0);
  addBox(root,0,0.72,0,1.94,0.62,4.5,body,true,true);
  addBox(root,0,1.15,-0.20,1.56,0.55,2.2,body,true);
  addBox(root,0,1.18,-0.18,1.43,0.42,1.93,glass);
  addBox(root,0,0.46,1.98,1.74,0.16,0.38,dark);
  addBox(root,0,0.48,-2.0,1.6,0.18,0.30,dark);
  for(const side of [-1,1]){
    addBox(root,side*0.86,0.83,-0.12,0.08,0.06,0.75,metal);
    addBox(root,side*0.77,0.78,2.22,0.25,0.1,0.06,light);
    addBox(root,side*0.77,0.77,-2.22,0.25,0.1,0.06,mat(0xff2020,0.2,0,0x9d0202,2));
    for(const z of [-1.45,1.42]){
      const wheelG=new THREE.Group();wheelG.position.set(side*1.01,0.43,z);
      const wheel=new THREE.Mesh(new THREE.CylinderGeometry(0.40,0.40,0.22,24),dark);wheel.rotation.z=Math.PI/2;wheelG.add(wheel);
      const rim=new THREE.Mesh(new THREE.CylinderGeometry(0.24,0.24,0.24,16),metal);rim.rotation.z=Math.PI/2;wheelG.add(rim);
      root.add(wheelG);wheelNodes.push({node:wheelG,front:z>0});
    }
  }
  carVisual=root;carGroup.add(root);attachCarEffects();
}

function recolorObject(object, hex) {
  const paint = new THREE.Color(hex);
  object.traverse((child) => {
    if (!child.isMesh) return;
    child.castShadow = true; child.receiveShadow = true;
    const apply = (source) => {
      if (!source) return source;
      const material = source.clone();
      if (/Paint_Deep_Electric_Cyan|Paint|Body/i.test(material.name || "")) {
        material.color.copy(paint);
        material.metalness = Math.max(material.metalness || 0, 0.68);
        material.roughness = Math.min(material.roughness || 0.3, 0.28);
      }
      return material;
    };
    child.material = Array.isArray(child.material) ? child.material.map(apply) : apply(child.material);
  });
}

function buildProceduralCarVariant(index) {
  const root=new THREE.Group();
  const bodyMat=mat(state.selectedPaint,0.24,0.72);
  const darkMat=mat(0x0a121b,0.36,0.55);
  const glassMat=mat(0x082536,0.11,0.42);
  const metalMat=mat(0xa9c5ce,0.22,0.88);
  const headMat=mat(0xeafaff,0.14,0.1,0x9eeeff,3.4);
  const tailMat=mat(0xff284d,0.17,0.08,0xff123a,2.6);

  // Each model has its own body plan and cabin proportions. These are
  // separate procedural designs, not recolours of the PULSE GT mesh.
  const designs=[
    null,
    {
      label:"VORTEX",
      stations:[[2.28,.48,.68],[1.90,.78,.78],[1.15,.88,.81],[.20,.86,.78],[-.95,.96,.75],[-1.78,.77,.70],[-2.22,.48,.62]],
      canopy:{shape:"capsule",scale:[.62,.29,.96],position:[0,.97,-.18]},
      groundClearance:.40,wheelRadius:.35,track:.91,wheelBase:1.42
    },
    {
      label:"TITAN",
      stations:[[2.20,.74,.88],[1.75,1.02,.98],[.90,1.08,1.02],[-.55,1.10,.98],[-1.55,1.04,.91],[-2.05,.78,.84]],
      canopy:{shape:"box",scale:[1.50,.59,1.92],position:[0,1.12,-.24]},
      groundClearance:.49,wheelRadius:.43,track:1.02,wheelBase:1.48
    },
    {
      label:"AERO",
      stations:[[2.35,.40,.63],[1.85,.70,.73],[.92,.82,.75],[-.30,.78,.72],[-1.35,.66,.68],[-2.12,.42,.61]],
      canopy:{shape:"capsule",scale:[.58,.31,.98],position:[0,.91,-.12]},
      groundClearance:.36,wheelRadius:.33,track:.85,wheelBase:1.38
    }
  ];
  const spec=designs[index]||designs[1];
  const ring=[
    [-.84,.55],[-1.0,.74],[-.70,.94],[0,1.02],
    [.70,.94],[1.0,.74],[.84,.55],[0,.47]
  ];
  const vertices=[],faces=[];
  for(const [z,width,height] of spec.stations){
    for(const [xf,yf] of ring){
      vertices.push([xf*width, spec.groundClearance+(yf*height), z]);
    }
  }
  const ringSize=ring.length;
  for(let s=0;s<spec.stations.length-1;s++){
    for(let i=0;i<ringSize;i++){
      const a=s*ringSize+i,b=s*ringSize+(i+1)%ringSize;
      const d=(s+1)*ringSize+i,e=(s+1)*ringSize+(i+1)%ringSize;
      faces.push([a,b,e,d]);
    }
  }
  faces.push([...Array(ringSize).keys()].reverse());
  const last=(spec.stations.length-1)*ringSize;
  faces.push([...Array(ringSize).keys()].map(i=>last+i));
  const positions=vertices.flat();
  const indices=faces.flat();
  const hullGeometry=new THREE.BufferGeometry();
  hullGeometry.setAttribute("position",new THREE.Float32BufferAttribute(positions,3));
  hullGeometry.setIndex(indices);
  hullGeometry.computeVertexNormals();
  const hull=new THREE.Mesh(hullGeometry,bodyMat);
  hull.castShadow=true;hull.receiveShadow=true;root.add(hull);

  // Cabin silhouettes intentionally differ: a low glass capsule, a tall
  // squared touring cabin, and a teardrop canopy.
  const canopyGeometry=spec.canopy.shape==="box"
    ? new THREE.BoxGeometry(1,1,1)
    : new THREE.SphereGeometry(1,20,14);
  const canopy=new THREE.Mesh(canopyGeometry,glassMat);
  canopy.scale.set(...spec.canopy.scale);
  canopy.position.set(...spec.canopy.position);
  canopy.castShadow=true;root.add(canopy);

  // Contrasting roof spine and front/rear aero details.
  const roofSpine=addBox(root,0,spec.canopy.position[1]+spec.canopy.scale[1]*0.80,-0.20,
    index===2?0.10:0.055,0.035,index===1?1.55:1.15,metalMat,false);
  if(index===1){
    // Vortex: low wedge, oversize rear wing and side canards.
    addBox(root,0,.91,-1.94,1.92,.10,.27,darkMat);
    for(const side of [-1,1]){
      addBox(root,side*.70,1.08,-1.90,.08,.34,.09,darkMat);
      addBox(root,side*.96,.62,1.25,.25,.08,.58,bodyMat);
      addBox(root,side*.98,.52,1.55,.20,.05,.38,metalMat);
    }
    addBox(root,0,.47,2.18,1.78,.10,.38,darkMat);
    addBox(root,0,.55,-2.18,1.58,.08,.25,tailMat);
  }else if(index===2){
    // Titan: squared roofline, broad bumpers, chunky arch surrounds and roof bars.
    addBox(root,0,.60,2.12,2.05,.18,.38,darkMat);
    addBox(root,0,.68,-2.08,2.08,.20,.35,darkMat);
    for(const side of [-1,1]){
      for(const z of [-1.47,1.43]){
        const arch=new THREE.Mesh(new THREE.TorusGeometry(.51,.075,8,24,Math.PI),darkMat);
        arch.rotation.z=Math.PI;
        arch.position.set(side*1.0,.52,z);
        root.add(arch);
      }
      addBox(root,side*.82,1.52,-.28,.09,.09,1.8,metalMat);
    }
    addBox(root,0,1.50,-.28,1.85,.08,.09,metalMat);
  }else{
    // Aero: tapered nose, split rear fins and illuminated side pods.
    const glowMat=mat(state.selectedPaint,.22,.35,state.selectedPaint,1.8);
    for(const side of [-1,1]){
      addBox(root,side*.72,.48,-1.82,.11,.08,.72,glowMat);
      const fin=addBox(root,side*.62,.72,-1.62,.055,.34,.70,bodyMat);
      fin.rotation.x=-.10;
      addBox(root,side*.45,.48,1.75,.28,.07,.52,darkMat);
    }
    addBox(root,0,.55,2.24,1.42,.07,.18,headMat);
  }

  // Four separate visual wheel assemblies for animation and variant-specific stance.
  wheelNodes=[];
  const tireMat=mat(0x070b10,.82,.02);
  const rimMat=mat(index===1?0xd0e7ec:index===2?0xd59a48:0x9eeeff,.22,.90);
  for(const side of [-1,1]){
    for(const z of [-spec.wheelBase,spec.wheelBase]){
      const wheelGroup=new THREE.Group();
      wheelGroup.position.set(side*spec.track,spec.wheelRadius,z);
      const tire=new THREE.Mesh(new THREE.CylinderGeometry(spec.wheelRadius,spec.wheelRadius,.24,24),tireMat);
      tire.rotation.z=Math.PI/2;tire.castShadow=true;wheelGroup.add(tire);
      const rim=new THREE.Mesh(new THREE.CylinderGeometry(spec.wheelRadius*.57,spec.wheelRadius*.57,.255,20),rimMat);
      rim.rotation.z=Math.PI/2;wheelGroup.add(rim);
      const hub=new THREE.Mesh(new THREE.CylinderGeometry(.075,.075,.27,16),metalMat);
      hub.rotation.z=Math.PI/2;wheelGroup.add(hub);
      root.add(wheelGroup);
      wheelNodes.push({node:wheelGroup,front:z>0});
      if(index===2){
        const fender=addBox(root,side*spec.track,.93,z, .28,.22,.95,darkMat);
        fender.position.x=side*spec.track;
      }
    }
    const lamp=addBox(root,side*.62,.73,2.18,.32,.095,.07,headMat);
    const tail=addBox(root,side*.66,.73,-2.16,.42,.09,.07,tailMat);
  }
  // Name the model root to support diagnostics and future selectable skins.
  root.name=spec.label+"_PROCEDURAL_MODEL";
  root.userData.vehicleDesign=spec.label;
  root.userData.proceduralVariant=true;
  window.__NEON_DISTRICT_VEHICLE_DESIGN=spec.label;
  carGroup.add(root);
  carVisual=root;
  attachCarEffects();
}

function rebuildPlayerCar() {
  if (!carGroup) return;
  carGroup.clear(); wheelNodes=[];boostFxGroup=null;
  if (state.selectedCar!==0) {
    buildProceduralCarVariant(state.selectedCar);
    return;
  }
  if (!carModelTemplate) { window.__NEON_DISTRICT_VEHICLE_DESIGN="PULSE GT FALLBACK"; buildFallbackCar(); return; }
  window.__NEON_DISTRICT_VEHICLE_DESIGN="PULSE GT";
  const model=carModelTemplate.clone(true);
  model.rotation.y=Math.PI/2;
  model.updateMatrixWorld(true);
  let box=new THREE.Box3().setFromObject(model);
  const size=new THREE.Vector3(); box.getSize(size);
  const length=Math.max(size.x,size.z,0.01);
  const scale=4.55/length;
  model.scale.setScalar(scale);
  model.updateMatrixWorld(true);
  box=new THREE.Box3().setFromObject(model);
  const center=new THREE.Vector3();box.getCenter(center);
  model.position.set(-center.x,-box.min.y,-center.z);
  recolorObject(model,state.selectedPaint);
  carGroup.add(model);
  carVisual=model;
  model.traverse((obj)=>{
    if(obj.name==="Wheel_FL"||obj.name==="Wheel_FR"||obj.name==="Wheel_RL"||obj.name==="Wheel_RR") {
      wheelNodes.push({node:obj,front:obj.name==="Wheel_FL"||obj.name==="Wheel_FR"});
    }
  });
  attachCarEffects();
}

function buildRain() {
  const count=1450;
  rainPositions=new Float32Array(count*3);
  rainLinePositions=new Float32Array(count*6);
  rainVelocity=new Float32Array(count);
  for(let i=0;i<count;i++){
    const x=rand(-190,190),y=rand(1,90),z=rand(-190,190);
    rainPositions[i*3]=x;rainPositions[i*3+1]=y;rainPositions[i*3+2]=z;
    rainLinePositions[i*6]=x;rainLinePositions[i*6+1]=y;rainLinePositions[i*6+2]=z;
    rainLinePositions[i*6+3]=x-0.18;rainLinePositions[i*6+4]=y-1.6;rainLinePositions[i*6+5]=z+0.05;
    rainVelocity[i]=rand(38,76);
  }
  const geo=new THREE.BufferGeometry();
  geo.setAttribute("position",new THREE.BufferAttribute(rainLinePositions,3));
  const material=new THREE.LineBasicMaterial({color:0x9bdff6,transparent:true,opacity:0.48,depthWrite:false});
  rainPoints=new THREE.LineSegments(geo,material);
  rainPoints.frustumCulled=false;
  scene.add(rainPoints);
}

function setWeather(weather) {
  state.weather=weather;
  const settings={
    clear:{fog:0.00175,fogColor:0x0a1723,background:0x071521,rain:0,roughness:0.44,water:0.28},
    light:{fog:0.0022,fogColor:0x0a1a27,background:0x071724,rain:0.50,roughness:0.23,water:0.14},
    heavy:{fog:0.0031,fogColor:0x101e2d,background:0x07111f,rain:1,roughness:0.12,water:0.07}
  }[weather]||{fog:0.003,fogColor:0x101e2d,background:0x07111f,rain:1,roughness:0.12,water:0.07};
  scene.fog.density=settings.fog;
  scene.fog.color.setHex(settings.fogColor);
  scene.background.setHex(settings.background);
  if(rainPoints){rainPoints.visible=settings.rain>0;rainPoints.material.opacity=0.24+settings.rain*0.4;}
  if(roadMaterial) roadMaterial.roughness=settings.roughness;
  if(waterMaterial) waterMaterial.roughness=settings.water;
  if(puddleMaterial){
    puddleMaterial.opacity=settings.rain*0.52;
    puddleMaterial.visible=settings.rain>0;
  }
  if(audioNodes?.rainGain) audioNodes.rainGain.gain.setTargetAtTime(settings.rain*0.06,audioNodes.ctx.currentTime,0.15);
  $("weatherSelect").value=weather;
  $("startWeather").value=weather;
  $("garageWeatherSelect").value=weather;
}

function buildWorld() {
  buildGround();
  createCityWalkways();
  buildCityBlocks();
  createTreesAndStreetFurniture();
  createStreetShelters();
  createPedestrians();
  createHarborAndHills();
  buildPulsePickups();
  buildTraffic();
  buildRain();
  createPlayerCar();
  buildLighting();
}

function buildTraffic() {
  for(let i=0;i<18;i++) createTrafficCar(i);
}

function updateTraffic(dt) {
  for(const car of trafficCars){
    if(car.vertical){
      car.group.position.z+=car.speed*dt;
      if(car.group.position.z>1210)car.group.position.z=-1210;
      if(car.group.position.z<-1210)car.group.position.z=1210;
    }else{
      car.group.position.x+=car.speed*dt;
      if(car.group.position.x>1210)car.group.position.x=-1210;
      if(car.group.position.x<-1210)car.group.position.x=1210;
    }
  }
}

function updateRain(dt) {
  if(!rainPoints?.visible)return;
  const position=rainPoints.geometry.attributes.position;
  const x=carGroup.position.x,z=carGroup.position.z;
  for(let i=0;i<rainVelocity.length;i++){
    let px=rainPositions[i*3],py=rainPositions[i*3+1],pz=rainPositions[i*3+2];
    py-=rainVelocity[i]*dt;
    px-=5.8*dt;
    if(py<0){py=rand(45,90);px=rand(-185,185);pz=rand(-185,185);}
    rainPositions[i*3]=px;rainPositions[i*3+1]=py;rainPositions[i*3+2]=pz;
    const base=i*6;
    rainLinePositions[base]=px;rainLinePositions[base+1]=py;rainLinePositions[base+2]=pz;
    rainLinePositions[base+3]=px-0.18;rainLinePositions[base+4]=py-1.6;rainLinePositions[base+5]=pz+0.05;
  }
  rainPoints.position.set(x,0,z);
  position.needsUpdate=true;
}

function updateStorm(dt) {
  if(!stormLight)return;
  if(state.weather!=="heavy"){stormLight.intensity=0;return;}
  if(!state.nextLightningAt)state.nextLightningAt=state.elapsed+rand(18,32);
  if(state.elapsed>=state.nextLightningAt){
    state.lightningUntil=state.elapsed+0.32;
    state.nextLightningAt=state.elapsed+rand(22,38);
  }
  if(state.lightningUntil&&state.elapsed<state.lightningUntil){
    const t=(state.lightningUntil-state.elapsed)/0.32;
    stormLight.intensity=2.6+Math.sin(state.elapsed*95)*0.8+Math.max(0,t)*0.8;
  }else{
    stormLight.intensity=0;
  }
}

function playArcadeChime() {
  if(!audioNodes||audioNodes.ctx.state!=="running")return;
  const ctx=audioNodes.ctx,now=ctx.currentTime;
  [880,1174.66,1568].forEach((frequency,index)=>{
    const osc=ctx.createOscillator(),gain=ctx.createGain();
    osc.type="sine";osc.frequency.setValueAtTime(frequency,now+index*.045);
    gain.gain.setValueAtTime(.0001,now+index*.045);
    gain.gain.exponentialRampToValueAtTime(.11,now+index*.045+.012);
    gain.gain.exponentialRampToValueAtTime(.0001,now+index*.045+.22);
    osc.connect(gain);gain.connect(audioNodes.master);
    osc.start(now+index*.045);osc.stop(now+index*.045+.24);
  });
}

function initAudio() {
  if(audioNodes)return;
  const AudioContext=window.AudioContext||window.webkitAudioContext;
  if(!AudioContext){toast("This browser does not support Web Audio.");return;}
  const ctx=new AudioContext();
  const master=ctx.createGain();master.gain.value=state.soundEnabled?0.58:0;master.connect(ctx.destination);
  const engine=ctx.createOscillator();engine.type="sawtooth";engine.frequency.value=58;
  const engineFilter=ctx.createBiquadFilter();engineFilter.type="lowpass";engineFilter.frequency.value=260;
  const engineGain=ctx.createGain();engineGain.gain.value=0.12;
  engine.connect(engineFilter);engineFilter.connect(engineGain);engineGain.connect(master);engine.start();
  const engine2=ctx.createOscillator();engine2.type="triangle";engine2.frequency.value=116;
  const engineGain2=ctx.createGain();engineGain2.gain.value=0.035;engine2.connect(engineGain2);engineGain2.connect(master);engine2.start();
  const boostTone=ctx.createOscillator();boostTone.type="triangle";boostTone.frequency.value=520;
  const boostToneGain=ctx.createGain();boostToneGain.gain.value=0;boostTone.connect(boostToneGain);boostToneGain.connect(master);boostTone.start();
  const noiseBuffer=ctx.createBuffer(1,ctx.sampleRate*2,ctx.sampleRate);
  const noiseData=noiseBuffer.getChannelData(0);
  for(let i=0;i<noiseData.length;i++)noiseData[i]=Math.random()*2-1;
  const noise=ctx.createBufferSource();noise.buffer=noiseBuffer;noise.loop=true;
  const rainFilter=ctx.createBiquadFilter();rainFilter.type="lowpass";rainFilter.frequency.value=720;
  const rainGain=ctx.createGain();rainGain.gain.value=state.weather==="clear"?0:0.045;
  noise.connect(rainFilter);rainFilter.connect(rainGain);rainGain.connect(master);noise.start();
  const cityOsc=ctx.createOscillator();cityOsc.type="sine";cityOsc.frequency.value=48;
  const cityGain=ctx.createGain();cityGain.gain.value=0.018;cityOsc.connect(cityGain);cityGain.connect(master);cityOsc.start();
  audioNodes={ctx,master,engine,engine2,engineFilter,engineGain,engineGain2,boostTone,boostToneGain,rainGain,cityOsc,cityGain};
  if(ctx.state==="suspended")ctx.resume();
}

function updateAudio() {
  if(!audioNodes)return;
  const {ctx,engine,engine2,engineFilter,engineGain,engineGain2,boostTone,boostToneGain,master}=audioNodes;
  const speed=Math.abs(state.speed);
  const now=ctx.currentTime;
  engine.frequency.setTargetAtTime(46+speed*3.6,now,0.07);
  engine2.frequency.setTargetAtTime(88+speed*7.1,now,0.08);
  engineFilter.frequency.setTargetAtTime(180+speed*17,now,0.10);
  engineGain.gain.setTargetAtTime(0.055+Math.min(speed/70,1)*0.16,now,0.12);
  engineGain2.gain.setTargetAtTime(0.015+Math.min(speed/80,1)*0.035,now,0.12);
  boostTone.frequency.setTargetAtTime(420+Math.abs(state.speed)*3,now,0.05);
  boostToneGain.gain.setTargetAtTime(state.boostActive?0.075:0,now,0.06);
  if(!state.soundEnabled)master.gain.setTargetAtTime(0,now,0.05);
  else master.gain.setTargetAtTime(0.58,now,0.08);
}

function currentInput() {
  const k=state.keys,t=state.touch;
  const throttle=(k.KeyW||k.ArrowUp||t.throttle)?1:0;
  const brake=(k.KeyS||k.ArrowDown||t.brake)?1:0;
  const left=(k.KeyA||k.ArrowLeft||t.left)?1:0;
  const right=(k.KeyD||k.ArrowRight||t.right)?1:0;
  return {throttle,brake,steer:right-left,boost:!!(k.Space||t.boost)};
}

function updatePhysics(dt) {
  if(!state.started||state.paused||state.tour)return;
  const preset=CAR_PRESETS[state.selectedCar];
  const input=currentInput();
  window.__NEON_DISTRICT_INPUT_STATE={...input,started:state.started,paused:state.paused,tour:state.tour,speed:state.speed,x:carGroup.position.x,z:carGroup.position.z};
  const previous=carGroup.position.clone();
  let speed=state.speed;

  // Deliberately simplified arcade movement: direct steering and a fictional
  // energy pulse replace real-world vehicle dynamics or stunt mechanics.
  if(input.throttle) speed+=preset.accel*dt;
  if(input.brake) speed-=30*dt;
  if(input.boost&&state.boostEnergy>0){
    state.boostEnergy=Math.max(0,state.boostEnergy-42*dt);
    speed+=28*dt;
    state.boostActive=true;
    if(boostFxGroup){
      boostFxGroup.visible=true;
      const pulse=0.88+Math.sin(state.elapsed*32)*0.12;
      boostFxGroup.scale.setScalar(pulse);
    }
    const points=Math.max(1,Math.round((12+Math.max(speed,0)*0.35)*dt));
    state.pulseScore+=points;
    state.boostChain+=points;
  }else{
    state.boostEnergy=Math.min(100,state.boostEnergy+15*dt);
    state.boostActive=false;
    if(boostFxGroup)boostFxGroup.visible=false;
    state.boostChain=0;
  }
  updatePulseHud();
  window.__NEON_DISTRICT_BOOST_STATE={
    active:state.boostActive,
    score:state.pulseScore,
    energy:state.boostEnergy,
    inputBoost:input.boost
  };
  speed=clamp(speed,-8,preset.topSpeed);
  speed*=Math.exp(-(input.throttle?0.12:0.48)*dt);

  const turnRate=0.92*preset.steer;
  state.yaw+=input.steer*turnRate*dt*(speed<0?-1:1);
  const forward=new THREE.Vector3(Math.sin(state.yaw),0,Math.cos(state.yaw));
  state.velocity.copy(forward).multiplyScalar(speed);
  carGroup.position.addScaledVector(state.velocity,dt);
  carGroup.rotation.y=state.yaw;
  state.speed=speed;

  // Arcade collision response: stop and gently bounce back from city props.
  let collided=false;
  for(const b of cityColliders){
    if(Math.abs(carGroup.position.x-b.x)>b.w/2+3.1||Math.abs(carGroup.position.z-b.z)>b.d/2+3.1)continue;
    const cx=clamp(carGroup.position.x,b.x-b.w/2,b.x+b.w/2);
    const cz=clamp(carGroup.position.z,b.z-b.d/2,b.z+b.d/2);
    const dx=carGroup.position.x-cx,dz=carGroup.position.z-cz;
    if(dx*dx+dz*dz<2.9*2.9){
      collided=true;
      break;
    }
  }
  if(!collided){
    for(const traffic of trafficCars){
      const dx=carGroup.position.x-traffic.group.position.x,dz=carGroup.position.z-traffic.group.position.z;
      if(dx*dx+dz*dz<12.2){collided=true;break;}
    }
  }
  if(collided){
    carGroup.position.copy(previous);
    state.speed*= -0.12;
    state.velocity.copy(forward).multiplyScalar(state.speed);
    toast("CITY BUMPER — your pulse car is reset.",850);
  }
  carGroup.position.x=clamp(carGroup.position.x,-1205,1205);
  carGroup.position.z=clamp(carGroup.position.z,-1205,1205);

  // Animate named wheel pivots for visual feedback only.
  const wheelSpin=state.speed*dt*0.75;
  for(const ref of wheelNodes){
    if(ref.front)ref.node.rotation.y=input.steer*0.24;
    ref.node.rotation.x+=wheelSpin;
  }
  if(carGroup.position.x>1035&&carGroup.position.x<1295&&Math.abs(carGroup.position.z)<9)carGroup.position.y=4.6;
  else carGroup.position.y=0.02;
  if(previous.distanceTo(carGroup.position)>12)carGroup.position.copy(previous);
}
function updateCamera(dt) {
  if(!carGroup)return;
  if(state.tour){
    state.tourTime+=dt*0.075;
    const a=state.tourTime;
    const target=new THREE.Vector3(0,28,0);
    const radius=520+Math.sin(a*0.4)*180;
    const wanted=new THREE.Vector3(Math.cos(a)*radius,190+Math.sin(a*0.8)*35,Math.sin(a)*radius);
    camera.position.lerp(wanted,1-Math.exp(-0.75*dt));
    camera.lookAt(target);
    return;
  }
  const f=new THREE.Vector3(Math.sin(state.yaw),0,Math.cos(state.yaw));
  const r=new THREE.Vector3(Math.cos(state.yaw),0,-Math.sin(state.yaw));
  const p=carGroup.position;
  let wanted=new THREE.Vector3(),target=new THREE.Vector3();
  if(state.cameraMode===0){
    wanted.copy(p).addScaledVector(f,-8.8).add(new THREE.Vector3(0,3.4,0));
    target.copy(p).addScaledVector(f,4.2).add(new THREE.Vector3(0,1.1,0));
  }else if(state.cameraMode===1){
    wanted.copy(p).addScaledVector(f,1.05).add(new THREE.Vector3(0,1.38,0));
    target.copy(p).addScaledVector(f,24).add(new THREE.Vector3(0,1.1,0));
  }else if(state.cameraMode===2){
    wanted.copy(p).addScaledVector(f,-0.20).addScaledVector(r,-0.30).add(new THREE.Vector3(0,1.23,0));
    target.copy(p).addScaledVector(f,30).add(new THREE.Vector3(0,1.0,0));
  }else{
    wanted.copy(p).addScaledVector(f,-13).add(new THREE.Vector3(0,8.5,0));
    target.copy(p).add(new THREE.Vector3(0,0.8,0));
  }
  const alpha=1-Math.exp(-(state.cameraMode===2?12:5.5)*dt);
  camera.position.lerp(wanted,alpha);
  camera.lookAt(target);
  const targetFov=state.boostActive?76:68;
  camera.fov=THREE.MathUtils.lerp(camera.fov,targetFov,1-Math.exp(-3.8*dt));
  camera.updateProjectionMatrix();
}

function updateMinimap() {
  const canvas=$("minimap");if(!canvas)return;
  const ctx=canvas.getContext("2d"),w=canvas.width,h=canvas.height;
  ctx.clearRect(0,0,w,h);
  ctx.fillStyle="#061522";ctx.fillRect(0,0,w,h);
  const scale=w/2400;
  ctx.strokeStyle="rgba(118,157,172,.62)";ctx.lineWidth=2.4;
  for(const c of world.roadCoords){
    const x=w/2+c*scale,y=h/2+c*scale;
    ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke();
    ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();
  }
  ctx.fillStyle="rgba(8,83,111,.8)";ctx.fillRect(w/2+1035*scale,0,260*scale,h);
  // District names, deliberately subtle so the player marker stays clear.
  ctx.fillStyle="rgba(140,186,198,.78)";ctx.font="bold 9px Arial";
  ctx.fillText("NEON CORE",6,14);ctx.fillText("HARBOR",w-54,14);ctx.fillText("OLD HEIGHTS",6,h-8);
  const x=w/2+carGroup.position.x*scale,z=h/2+carGroup.position.z*scale;
  ctx.save();ctx.translate(x,z);ctx.rotate(-state.yaw);
  ctx.fillStyle="#44f3ed";ctx.shadowColor="#44f3ed";ctx.shadowBlur=13;
  ctx.beginPath();ctx.moveTo(0,-8);ctx.lineTo(5,6);ctx.lineTo(0,3);ctx.lineTo(-5,6);ctx.closePath();ctx.fill();
  ctx.restore();
  ctx.fillStyle="rgba(255,255,255,.55)";
  for(const c of trafficCars){
    const tx=w/2+c.group.position.x*scale,tz=h/2+c.group.position.z*scale;
    ctx.fillRect(tx-1.5,tz-1.5,3,3);
  }
  ctx.fillStyle="#39e8f2";
  for(const item of pickupItems){
    if(!item.active)continue;
    const sx=w/2+item.group.position.x*scale,sz=h/2+item.group.position.z*scale;
    ctx.save();ctx.translate(sx,sz);ctx.rotate(Math.PI/4);ctx.fillRect(-2.5,-2.5,5,5);ctx.restore();
  }
}

function updateFirstMinuteGuide() {
  const steps = [
    "0–10s · ROLL OUT: hold W to pull away from the Neon Core starting point.",
    "10–20s · FIND YOUR LINE: use A and D to steer through the first wide junction.",
    "20–30s · FEEL THE CAR: ease off W, brake with S, then accelerate again.",
    "30–40s · PULSE BOOST: tap Space to spend a little energy for a short arcade burst.",
    "40–50s · CHANGE PERSPECTIVE: press C for hood, cockpit and cinematic cameras.",
    "50–60s · COLLECT: follow the cyan shard markers to recharge your pulse energy."
  ];
  const index = Math.floor(state.playTime / 10);
  $("tipText").textContent = index < steps.length ? steps[index] : "FREE DRIVE · change weather, choose a car or press V for the city tour.";
}

function updatePulseHud() {
  const score=$("pulseScore");
  const stateLabel=$("pulseState");
  const boostFill=$("boostFill");
  const shardCount=$("shardCount");
  if(score)score.textContent=String(state.pulseScore).padStart(6,"0");
  if(stateLabel)stateLabel.textContent=state.boostActive?"PULSE ACTIVE":state.boostEnergy>=99?"BOOST CHARGED":`CHARGE ${Math.round(state.boostEnergy)}%`;
  if(boostFill)boostFill.style.width=state.boostEnergy+"%";
  if(shardCount)shardCount.textContent=String(state.shardsCollected).padStart(2,"0");
}

function updateHud() {
  const speedUnits=Math.round(Math.abs(state.speed)*1.65);
  const maxUnits=Math.round(CAR_PRESETS[state.selectedCar].topSpeed*1.65);
  $("speedValue").textContent=String(speedUnits).padStart(3,"0");
  $("speedFill").style.width=(Math.min(speedUnits/Math.max(maxUnits,1),1)*100)+"%";
  $("gearLabel").textContent=state.speed<0?"BACK":"PULSE "+String(Math.max(1,Math.min(6,Math.floor(speedUnits/22)+1)));
  $("maxSpeedLabel").textContent="MAX "+maxUnits+" SPD";
  updatePulseHud();
  $("districtName").textContent=districtAt(carGroup.position.x,carGroup.position.z);
  $("fpsValue").textContent=Math.round(state.fps)+" FPS";
  updateMinimap();
}

function loop() {
  requestAnimationFrame(loop);
  if(!renderer||!scene)return;
  const dt=Math.min(clock.getDelta(),0.05);
  state.elapsed+=dt;
  updateTouchControlsVisibility();
  state.fps=THREE.MathUtils.lerp(state.fps,1/Math.max(dt,0.001),0.08);
  updateAdaptiveQuality(dt);
  updatePhysics(dt);
  if(state.started&&!state.paused&&!state.tour){state.playTime+=dt;updateFirstMinuteGuide();}
  updateTraffic(dt);
  updateRain(dt);
  updatePulsePickups(dt);
  updatePedestrians(dt);
  updateStorm(dt);
  updateCamera(dt);
  if(state.started&&!state.paused&&!state.tour){
    if(state.elapsed-state.lastHud>0.12){updateHud();state.lastHud=state.elapsed;}
    updateAudio();
  }
  if(waterMaterial)waterMaterial.emissiveIntensity=0.25+Math.sin(state.elapsed*0.7)*0.08;
  renderer.render(scene,camera);
  if(state.elapsed-lastStatsAt>0.5){
    window.__NEON_DISTRICT_STATS={
      fps:Math.round(state.fps),
      quality:renderQuality,
      drawCalls:renderer.info.render.calls,
      triangles:renderer.info.render.triangles,
      buildings:buildingsCount,
      traffic:trafficCars.length,
      collectibles:pickupItems.length,
      pedestrians:pedestrians.length
    };
    lastStatsAt=state.elapsed;
  }
}

function createCarChoiceMarkup(index) {
  const p=CAR_PRESETS[index];
  return '<button class="car-choice '+(index===state.selectedCar?'selected':'')+'" data-car="'+index+'" type="button">'+
    '<div class="car-swatch" style="--swatch:'+p.color+'"></div>'+
    '<strong>'+p.name+'</strong><small>'+p.handling+' · '+p.tagline+'</small></button>';
}

function renderCarChoices(containerId) {
  $(containerId).innerHTML=CAR_PRESETS.map((_,i)=>createCarChoiceMarkup(i)).join("");
  $(containerId).querySelectorAll("[data-car]").forEach(button=>{
    button.addEventListener("click",()=>{
      state.selectedCar=Number(button.dataset.car);
      if(state.started)rebuildPlayerCar();
      renderCarChoices("carChoices");renderCarChoices("garageChoices");
    });
  });
}

function showGarage() {
  $("garagePaintSelect").value=state.selectedPaint;
  $("garageWeatherSelect").value=state.weather;
  renderCarChoices("garageChoices");
  $("garageOverlay").hidden=false;
  state.paused=true;
}

function closeGarage() {
  $("garageOverlay").hidden=true;
  state.paused=false;
}

function toggleTour() {
  if(!state.started)return;
  state.tour=!state.tour;
  $("tourBanner").hidden=!state.tour;
  $("tourButton").classList.toggle("active",state.tour);
  $("statusText").textContent=state.tour?"SCENIC CITY TOUR":"ENGINE RUNNING";
  if(state.tour)toast("CITY TOUR — cinematic camera active. Press V to return.");
}

function togglePause() {
  if(!state.started||$("garageOverlay").hidden===false)return;
  state.paused=!state.paused;
  $("pauseOverlay").hidden=!state.paused;
}

function startGame() {
  state.selectedPaint=$("paintSelect").value;
  setWeather($("startWeather").value);
  state.started=true;state.paused=false;state.playTime=0;
  window.__NEON_DISTRICT_GAME_STARTED = true;
  updateFirstMinuteGuide();
  $("startScreen").hidden=true;$("hud").hidden=false;$("loadingScreen").classList.add("fade-away");
  updateTouchControlsVisibility();
  rebuildPlayerCar();
  initAudio();
  if(brandName){$("brandTag").hidden=false;$("brandTag").textContent=brandName.replace(/[<>]/g,"").slice(0,32).toUpperCase()+" · BRANDED GAME";}
  $("statusText").textContent="ENGINE RUNNING";
  toast("Welcome to NEON DISTRICT. Find a road and make it yours.");
  setTimeout(()=>toast("SPACE = PULSE BOOST · C = CAMERA · V = CITY TOUR",2500),4500);
}

function setupEvents() {
  $("startButton").addEventListener("click",startGame);
  $("cameraButton").addEventListener("click",cycleCamera);
  $("tourButton").addEventListener("click",toggleTour);
  $("garageButton").addEventListener("click",showGarage);
  $("closeGarage").addEventListener("click",closeGarage);
  $("applyGarage").addEventListener("click",()=>{
    state.selectedCar=Number($("garageChoices").querySelector(".selected")?.dataset.car??state.selectedCar);
    state.selectedPaint=$("garagePaintSelect").value;
    rebuildPlayerCar();setWeather($("garageWeatherSelect").value);closeGarage();
    $("paintSelect").value=state.selectedPaint;
    toast(CAR_PRESETS[state.selectedCar].name+" READY");
  });
  $("weatherSelect").addEventListener("change",e=>setWeather(e.target.value));
  $("startWeather").addEventListener("change",e=>setWeather(e.target.value));
  $("paintSelect").addEventListener("change",e=>{state.selectedPaint=e.target.value;rebuildPlayerCar();});
  $("garagePaintSelect").addEventListener("change",e=>{state.selectedPaint=e.target.value;});
  $("garageWeatherSelect").addEventListener("change",e=>setWeather(e.target.value));
  $("soundButton").addEventListener("click",()=>{
    state.soundEnabled=!state.soundEnabled;
    $("soundButton").innerHTML=state.soundEnabled?"SOUND <b>ON</b>":"SOUND <b>OFF</b>";
    if(audioNodes)audioNodes.master.gain.setTargetAtTime(state.soundEnabled?0.58:0,audioNodes.ctx.currentTime,0.08);
  });
  $("resumeButton").addEventListener("click",togglePause);
  $("pauseButton").addEventListener("click",togglePause);
  window.addEventListener("keydown",e=>{
    const target=e.target;
    if(target&&["INPUT","SELECT","TEXTAREA"].includes(target.tagName))return;
    state.keys[e.code]=true;
    if(["ArrowUp","ArrowDown","ArrowLeft","ArrowRight","Space"].includes(e.code))e.preventDefault();
    if(e.repeat)return;
    if(e.code==="KeyC")cycleCamera();
    if(e.code==="KeyV")toggleTour();
    if(e.code==="KeyG"&&state.started){if($("garageOverlay").hidden)showGarage();else closeGarage();}
    if(e.code==="Escape"&&state.started)togglePause();
    if(e.code==="KeyR"&&state.started)resetCar();
  });
  window.addEventListener("keyup",e=>{state.keys[e.code]=false;});
  window.addEventListener("blur",()=>{state.keys=Object.create(null);state.touch=Object.create(null);});
  document.querySelectorAll("[data-touch]").forEach(button=>{
    const key=button.dataset.touch;
    button.addEventListener("pointerdown",e=>{e.preventDefault();state.touch[key]=true;button.setPointerCapture?.(e.pointerId);});
    const release=()=>{state.touch[key]=false;};
    button.addEventListener("pointerup",release);button.addEventListener("pointercancel",release);button.addEventListener("lostpointercapture",release);
  });
}

function cycleCamera() {
  state.cameraMode=(state.cameraMode+1)%4;
  const labels=["CHASE","HOOD","COCKPIT","CINEMATIC"];
  $("cameraButton").innerHTML="CAM <b>"+labels[state.cameraMode]+"</b>";
  toast("CAMERA: "+labels[state.cameraMode],900);
}

function resetCar() {
  carGroup.position.set(0,0.02,0);state.yaw=0;state.speed=0;state.velocity.set(0,0,0);
  toast("VEHICLE RESET");
}

async function start() {
  initRenderer();
  await loadWorldPbrAssets();
  buildGround();
  createCityWalkways();
  buildCityBlocks();
  createTreesAndStreetFurniture();
  createStreetShelters();
  createPedestrians();
  createHarborAndHills();
  buildPulsePickups();
  buildTraffic();
  buildRain();
  createPlayerCar();
  buildLighting();
  setWeather("heavy");
  renderCarChoices("carChoices");
  renderCarChoices("garageChoices");
  setupEvents();
  $("loadingScreen").hidden=true;
  $("startScreen").hidden=false;
  if(brandName){
    $("brandTag").hidden=false;
    $("brandTag").textContent=brandName.replace(/[<>]/g,"").slice(0,32).toUpperCase()+" · DEMO WORLD";
  }
  loop();
  window.__NEON_DISTRICT_READY = true;
  console.info("NEON DISTRICT initialised", {buildings:buildingsCount,cars:CAR_PRESETS.length,three:THREE.REVISION});
}

start().catch(error => {
  console.error(error);
  $("fatalError").hidden=false;
  $("fatalError").textContent="The game could not initialise in this browser. Open the game in a current browser with WebGL enabled, then reload.";
});
