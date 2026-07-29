from picamera2 import Picamera2
import cv2, os, time, sys
import numpy as np

import moderngl

picam2 = Picamera2()
config = picam2.create_still_configuration(
    main= {
    "format": "BGR888",
    "size": (1456, 1088)    
    },
    raw={
    "format": "SBGGR10",
    "size": (1456, 1088)
}, buffer_count=1)
picam2.configure(config)
picam2.set_controls({
    "ExposureTime": 2000
})
picam2.start()
time.sleep(1)

raw = picam2.capture_array("raw")
print("Shape:", raw.shape)
print("Dtype:", raw.dtype)
start_time = time.time()
if(raw.dtype == np.uint8 and raw.shape == (1088, 1456 * 2 + 32)):
            raw_cropped = raw[:, :1456 * 2]
            unpackedCPU = raw_cropped.view(np.uint16)
end_time = time.time()
print("======CPU=====")
print("unpacked Shape:", unpackedCPU.shape)
print("unpacked Dtype:", unpackedCPU.dtype)
print(f"Elapsed for {(end_time - start_time)*1000:.2f} ms")



vertices = np.array([
    -1.0, -1.0, 0.0, 0.0,
     1.0, -1.0, 1.0, 0.0,
    -1.0,  1.0, 0.0, 1.0,
     1.0,  1.0, 1.0, 1.0,
], dtype='f4')

assert raw.shape == (1088, 2944) and raw.dtype == np.uint8
ctx = moderngl.create_standalone_context(require=300)

# Вершины (один раз)
# vertices = np.array([...], dtype='f4')
vbo = ctx.buffer(vertices.tobytes())

# Шейдерная программа (один раз)
prog = ctx.program(
    vertex_shader=open('vertex.glsl').read(),
    fragment_shader=open('unpack.glsl').read()
)
prog['u_raw'] = 0
prog['u_outputSize'] = (1456, 1088)

# FBO для результата (один раз)
output_tex = ctx.texture((1456, 1088), 1, dtype='u4')
output_fbo = ctx.framebuffer(color_attachments=[output_tex])

# VAO (один раз)
vao = ctx.vertex_array(prog, [(vbo, '2f 2f', 'in_vert', 'in_texcoord')])

# Текстура для raw (создаём один раз, будем обновлять данные)
raw_tex = ctx.texture((2944, 1088), 1, dtype='u1')  # без data=...

print("Initialization done.")

start_time = time.time()

# Обновляем данные текстуры (без пересоздания!)
raw_tex.write(raw.tobytes())

# Рендерим
raw_tex.use(0)
output_fbo.use()
vao.render(moderngl.TRIANGLE_STRIP)

result = output_fbo.read(components=1, dtype='u4')
unpacked = np.frombuffer(result, dtype=np.uint32).reshape((1088, 1456))

end_time = time.time()
print("======GPU=====")
print("unpacked Shape:", unpacked.shape)
print("unpacked Dtype:", unpacked.dtype)
print(f"Elapsed for {(end_time - start_time)*1000:.2f} ms")