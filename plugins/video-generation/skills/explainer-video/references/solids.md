# Solid parts with Sculta

Sculta (`github.com/wrong-nebula/sculta`, GPL-3.0) is a small command line tool written in Rust that makes solid 3D
parts from a short text file: boxes, cylinders, lathed shapes, gears, threads, with real cuts and bevels. It does what
we would open Blender for, without Blender. Tried on 2026-12-18 with version 0.4.7: a piston cut in half took 0.1 s.

Use it when a part needs holes, grooves, bevels, a thread or a gear, or when a cut must show solid metal inside. three.js
only clips a surface, so its cut parts are hollow shells unless you draw the cut face yourself. For plain lathes, boxes and
tubes, stay in three.js: one file less. It is a young project, so it stays outside `package.json`; only the `.glb` goes in
the workspace. It draws no video: three.js still does the light, the camera and the render.

1. Get the binary for this Mac from the releases page of the repository and check its sha256 against the one the release
   lists. Ask the user before installing anything. `sculta spec` prints the whole language in one page.
2. Write `src/videos/<series>/<id>/<part>.sculta`. Z is up; in the video Y is up, so the back of the model (+y) ends up at -z.
   Write no `units(...)`: a number is then a unit of the scene. A name that starts with `_` is a helper and is not exported.

   ```
   _body = cyl(4.3, 8.0, segs=96) | bevel(top_rim, 0.12, segs=3)
   _grooves = [pipe(4.6, 3.85, 0.22, at=(0,0,z)) for z in [3.2, 2.65, 2.05]]
   _whole = _body | cut(cyl(3.55, 6.2, segs=96, at=(0,0,-1.2))) | cut(union(_grooves)) | cut(cyl(1.1, 10, segs=64, axis=x, at=(0,0,-0.6)))
   piston = _whole | cut(box(20, 10, 20, at=(0,-5,0))) | smooth(angle=30)
   pin = pipe(1.08, 0.6, 7.2) | rot(0,90,0) | move(0,0,-0.6) | smooth(angle=30)
   ```
3. `sculta eval --strict --critique --scene --out public/art/<series>/<part>.glb --render /tmp/look.png <part>.sculta`.
   Look at the picture: four views. Every part must say `WT=ok` (closed, no holes in the skin).
4. Draw it inside a `Stage` with `Parts`. Each part gets its own material, so it can light up when the voice names it:

   ```tsx
   <Parts src="art/<series>/piston.glb">
     {(g) => (
       <mesh geometry={g.piston} castShadow receiveShadow>
         <meshStandardMaterial color="#d6d8db" metalness={0.5} roughness={0.5} emissive="#ffb000" emissiveIntensity={0.5 * named} />
       </mesh>
     )}
   </Parts>
   ```

   Metal above 0.7 with a roughness under 0.4 catches the lamp and blooms white inside holes.
