from django.db import models


class Document(models.Model):
    title = models.CharField(max_length=255)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class Question(models.Model):
    owner = models.ForeignKey("auth.User", on_delete=models.CASCADE)
    question = models.CharField(max_length=500)
    answer = models.TextField()
    sources = models.JSONField(default=list, blank=True)
    model_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.question[:80]
