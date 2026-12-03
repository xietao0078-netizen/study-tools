// 打包入口：只导出握弓页面用到的 three.js 部件（three@0.187.0，MIT）。
// 重新打包：在装了 three@0.187.0 的目录里运行
//   npx esbuild@0.25.10 three-entry.js --bundle --format=esm --minify --target=safari15 --legal-comments=none \
//     --banner:js='/* three.js r187 (MIT License, see three.LICENSE.txt) */' --outfile=three.bundle.min.js
export {
  WebGLRenderer, Scene, PerspectiveCamera, Group, Object3D, Mesh, Bone, SkinnedMesh,
  Vector2, Vector3, Vector4, Quaternion, Matrix4, Euler, Color, Box3, Sphere, MathUtils, Clock,
  DirectionalLight, HemisphereLight, AmbientLight, PMREMGenerator,
  MeshBasicMaterial, MeshStandardMaterial, MeshPhysicalMaterial, LineBasicMaterial, LineDashedMaterial,
  SphereGeometry, CylinderGeometry, ConeGeometry, TorusGeometry, TubeGeometry, BufferGeometry,
  BufferAttribute, Float32BufferAttribute, Line, LineLoop, EllipseCurve, CatmullRomCurve3,
  SRGBColorSpace, LinearSRGBColorSpace, ACESFilmicToneMapping, AgXToneMapping, NeutralToneMapping,
  PCFSoftShadowMap, VSMShadowMap, DoubleSide, FrontSide, AdditiveBlending, NormalBlending, ShaderChunk,
} from 'three';
export { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
export { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
export { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
