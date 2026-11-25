from transformers import pipeline

pipe = pipeline("image-text-to-text", model="google/gemma-3-4b-it")
messages = [
    {
        "role": "user",
        "content": [
            {"type": "image", "url": "https://huggingface.co/datasets/huggingface/documentation-images/resolve/main/p-blog/candy.JPG"},
            {"type": "text", "text": "What animal is on the candy?"}
        ]
    },
]

out = pipe(text=messages, max_new_tokens=50)
print(out[0]["generated_text"][-1]["content"])

'''
Let's analyze the candy in the image! 
The animal on the candy appears to be a **rabbit**. You can see the distinctive ears and small nose shape. 
Do you want to know anything more about the candy or the image
'''