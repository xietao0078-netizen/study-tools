// 压缩导出的 glb：去掉用不上的顶点色、AO/粗糙度贴图降到 1024、封闭模型改单面、
// 几何量化 + meshopt 压缩。
// 用法：node bow-hold/blender/optimize_glb.mjs <输入.glb> <输出.glb>
// 依赖：npm i @gltf-transform/core @gltf-transform/extensions @gltf-transform/functions meshoptimizer sharp
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, EXTMeshoptCompression } from '@gltf-transform/extensions';
import { prune, dedup, quantize, meshopt, textureCompress, weld } from '@gltf-transform/functions';
import { MeshoptEncoder, MeshoptDecoder } from 'meshoptimizer';
import sharp from 'sharp';

const [, , input, output] = process.argv;
await MeshoptEncoder.ready; await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder,
});
const doc = await io.read(input);
const root = doc.getRoot();

// 1) 手模型带的两组顶点色没用到
for (const mesh of root.listMeshes()) for (const prim of mesh.listPrimitives()) {
  for (const sem of prim.listSemantics()) if (sem.startsWith('COLOR_')) prim.setAttribute(sem, null);
}
// 2) 琴弓和手都是封闭的，单面渲染即可；袖子是开口的筒，保留双面
for (const mat of root.listMaterials()) {
  if (!['Shirt', 'Knit'].includes(mat.getName())) mat.setDoubleSided(false);
}
// 3) AO + 粗糙度贴图降到 1024（颜色和法线保留 2048，皮肤细节靠它们）
await doc.transform(
  textureCompress({ encoder: sharp, targetFormat: 'webp', resize: [1024, 1024], slots: /^(occlusion|metallicRoughness)/, quality: 85 }),
  prune(), dedup(),
  quantize({ quantizePosition: 14, quantizeNormal: 10, quantizeTexcoord: 12, quantizeWeight: 8 }),
  meshopt({ encoder: MeshoptEncoder, level: 'medium' }),
);
await io.write(output, doc);
const { statSync } = await import('node:fs');
console.log('wrote', output, statSync(output).size, 'bytes');
