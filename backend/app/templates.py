"""Mẫu prompt có sẵn. Chỉ được chép vào ô nhập khi người dùng bấm, không bao giờ tự thêm vào tác vụ.

Viết bằng tiếng Anh vì Wan 2.2 hiểu tiếng Anh tốt hơn; phần trong [ngoặc vuông] là chỗ để thay.
"""
CATEGORIES = {
    "cinematic": "Cinematic", "animation": "Animation", "fantasy": "Fantasy", "action": "Action",
    "product": "Product video", "realistic": "Realistic video", "nature": "Nature", "character": "Character movement",
}
TEMPLATES = [
    {"category": "cinematic", "title": "Cảnh mở đầu phim",
     "prompt": "Wide cinematic shot of [place] at golden hour, long shadows, light haze in the air, the camera slowly "
               "pushes forward, shallow depth of field, film grain."},
    {"category": "animation", "title": "Hoạt hình 2D",
     "prompt": "Stylized 2D animation of [character] in [place], clean line art, flat colors with soft shading, hair and "
               "clothes moving in the wind, the camera pans gently to the right."},
    {"category": "fantasy", "title": "Vùng đất kỳ ảo",
     "prompt": "A floating island with [landmark] above a sea of clouds, glowing particles drift upward, distant birds "
               "circle the peak, soft violet and gold light, the camera orbits slowly."},
    {"category": "action", "title": "Rượt đuổi",
     "prompt": "[Character] sprints through [place], dust kicking up behind each step, the camera tracks alongside at the "
               "same speed, dynamic low angle, motion blur on the background."},
    {"category": "product", "title": "Sản phẩm xoay chậm",
     "prompt": "Studio product shot of [product] on a dark reflective surface, the product rotates slowly, a soft light "
               "sweeps across its edge, clean background, macro detail."},
    {"category": "realistic", "title": "Đời thường chân thực",
     "prompt": "Realistic handheld footage of [person] doing [activity] in [place], natural window light, subtle camera "
               "movement, true-to-life colors."},
    {"category": "nature", "title": "Thiên nhiên",
     "prompt": "[Landscape] at sunrise, mist rolling over the ground, leaves and grass sway in a light breeze, sun rays "
               "through the trees, the camera glides slowly forward."},
    {"category": "character", "title": "Chuyển động nhân vật",
     "prompt": "Full body shot of [character] turning around and walking toward the camera, natural weight shift and arm "
               "swing, steady camera, plain background."},
]
