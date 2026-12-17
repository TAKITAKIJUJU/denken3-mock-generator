import pytest
from tools.specialist.japanese import lint
from tools.specialist.knowledge_engine import natural

def test_word_boundary():
    assert natural('事故に備える。')=='事故に備える。'
    lint('事故に備える。したがって、1.76 × 10¹¹')

@pytest.mark.parametrize('text',['事したがって','900000','。。','、、','{{x}}','{value}'])
def test_reject(text):
    with pytest.raises(ValueError):lint(text)
