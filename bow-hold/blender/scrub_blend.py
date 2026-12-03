"""去掉 .blend 里记录的本机路径，再用 zstd 压缩。

Blender 存文件时会记下保存位置的完整路径（里面有用户名）；路径字段被改短后，旧路径的后半截还会留在结尾的空字节后面。
这个脚本把含本机路径字样的整段字符串清掉：带文件名的（贴图、.blend）换成「//文件名」，其余清空。
只在原地改字节、不改变文件结构。最后列出文件里剩下的所有路径，请人看一眼。

用法：python3 bow-hold/blender/scrub_blend.py <.blend（压缩或未压缩都行）> <输出 .blend> [其他要清掉的字样 ...]
需要系统里有 zstd 命令。清完建议再用 Blender 打开看贴图路径（文件 → 外部数据 → 报告缺失文件）。
"""
import os, re, subprocess, sys

src, out, extra = sys.argv[1], sys.argv[2], sys.argv[3:]
raw = open(src, 'rb').read()
if raw[:4] == b'\x28\xb5\x2f\xfd':
    raw = subprocess.run(['zstd', '-d', '-c', '-q', src], capture_output=True, check=True).stdout
assert raw[:7] == b'BLENDER', '不是 .blend 文件'
data = bytearray(raw)
user = os.path.basename(os.path.expanduser('~'))
frags = [b'/Users/', b'/private/', b'/home/', b'/tmp/', b'/var/folders/', b'C:\\Users\\', b'-Users-']
frags += [w.encode() for w in [user] + extra if len(w) >= 3]
n = 0
for f in frags:
    for m in list(re.finditer(re.escape(f), bytes(data))):
        s = data.rfind(b'\x00', 0, m.start()) + 1          # 这段字符串的开头
        e = data.find(b'\x00', m.end())                     # 结尾
        island = bytes(data[s:e])
        if f not in island:
            continue                                        # 前面已经清过
        if not re.fullmatch(rb'[\x20-\x7e\x80-\xff]{1,1023}', island):
            sys.exit(f'第 {m.start()} 字节附近不像文字，没敢改，请人工看')
        name = re.split(rb'[/\\]', island)[-1]
        repl = b'//' + name if re.search(rb'\.(png|jpe?g|tga|exr|hdr|webp|blend)$', name, re.I) else b''
        repl = repl[: e - s]
        data[s:e] = repl + b'\x00' * (e - s - len(repl))
        n += 1
left = [f.decode() for f in frags if f in data]
assert not left, f'还有没清掉的：{left}'
open(out + '.raw', 'wb').write(data)
subprocess.run(['zstd', '-q', '-19', '-f', out + '.raw', '-o', out], check=True)
os.remove(out + '.raw')
print(f'清掉 {n} 段路径；写出 {out}（{os.path.getsize(out)} 字节）')
print('文件里剩下的路径（Blender 自带画笔库的除外）：')
for m in re.finditer(rb'[\x20-\x7e]{4,}', data):
    t = m.group(0)
    if b'/' in t and re.search(rb'\.(png|jpe?g|tga|exr|hdr|webp|blend|glb|fbx)\b|//', t) and not t.startswith(b'brushes/'):
        print('   ', t.decode(errors='replace')[:120])
