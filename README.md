# guliyev.cloud

My portfolio. A static site (Vite + TypeScript + three.js). The 3D board in the hero
is modeled by [`blender/board.py`](blender/board.py), a Blender script that builds the
board, exports `board.glb` and the trace routes, and renders the poster used as the
fallback and the social preview image. In the browser, signal pulses run along those
same routes in a small shader, with bloom.

```sh
npm install
npm run dev      # local
npm run build    # static site in dist/

# regenerate the model (Blender 4.2+; GPU render with OptiX if available)
blender -b --factory-startup --python blender/board.py -- blender/out --render
npx @gltf-transform/cli optimize blender/out/board.glb public/assets/board.glb --compress meshopt
cp blender/out/routes.json public/assets/
```
