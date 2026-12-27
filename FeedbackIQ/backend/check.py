from bertopic import BERTopic
topic_model = BERTopic.load("topic_model")
print((topic_model.get_topic_info()["Topic"] != -1).sum())